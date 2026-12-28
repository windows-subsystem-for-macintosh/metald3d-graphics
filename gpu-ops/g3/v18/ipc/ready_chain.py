#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read ONE v15 boot, emit only numeric IPC evidence and derived status fields."""
import argparse
from collections import Counter, defaultdict
import json
import re


PREFIX = re.compile(r"^(?:\d{4}-\d\d-\d\dT[\d:.]+Z\s+)?\s*")
SEND = re.compile(
    r"ipc-send seq \d+ tid (\d+) pid (\d+) proc tccd msg \d+ size (\d+) -> name (?:0x[0-9a-f]+|0)"
    r" id (\d+) gen (\d+) right \d+ recv-task (-?\d+) recv-pid (-?\d+) q (\d+) nsets \d+")
FIELDS = {
    "pop": "rseq id gen from q", "out": "rseq err", "desc": "rseq via vgen from id gen name",
    "hook": "id gen name cookie set q ready", "clear": "id gen name cookie",
    "knote": "stage name cookie id gen kq wl enabled busy active listed serving thread requested owner",
    "rejected": "name cookie", "busy": "wl thread other", "fault": "wl thread",
    "service": "wl thread events returning", "deliver": "wl thread name cookie err",
    "thread": "thread", "rename": "thread old", "rebind": "wl thread old", "limit": "",
}


def parse_event(line, index):
    _, kind, *args = line.split()
    keys = ["n", "pid", "task", "tid", *FIELDS[kind].split()]
    if len(args) != len(keys):
        raise ValueError
    row = {"event": kind, "line": index}
    for pair, key in zip(args, keys):
        k, val = pair.split("=")
        if k != key or not re.fullmatch(r"-?\d{1,20}", val):
            raise ValueError
        row[key] = int(val)
    return row


def port(ev):
    return ev["id"], ev["gen"]


def summarize(pid, task, rows, sends):
    rows.sort(key=lambda e: e["n"])
    numbers = Counter(e["n"] for e in rows)
    result = dict(pid=pid, task=task, records=len(rows), limit=any(e["event"] == "limit" for e in rows),
                  ticket_gaps=max(numbers) - len(numbers),
                  duplicates=sum(n - 1 for n in numbers.values()), ports=[])
    if result["duplicates"] or min(numbers) < 1 or max(numbers) > 8193:
        result["ambiguous"] = True  # A concatenated boot or reused identity. Do not join.
        return result

    by_kind = defaultdict(list)
    threads = {}
    for e in rows:
        kind = e["event"]
        by_kind[kind].append(e)
        if kind == "rename":
            threads.pop(e["old"], None)
        if kind in ("thread", "rename"):
            threads[e["thread"]] = e
        elif kind == "knote" and e["serving"] and e["thread"] in threads:
            reg = threads[e["thread"]]
            e.update(servicer_tid=reg["tid"], registration_line=reg["line"])

    def key(e):
        return e["tid"], e["rseq"]

    popped = {key(e): e for e in by_kind["pop"]}
    outputs = {key(e): e for e in by_kind["out"]}

    def finish(e):
        out = outputs.get(key(e))
        return out if out and out["n"] > e["n"] else None

    def descriptor(d):
        pop = popped.get(key(d))
        out = finish(d)
        valid = bool(pop and pop["n"] < d["n"] and port(pop) == (d["via"], d["vgen"])
                     and pop["from"] == d["from"] and out and out["err"] == 0
                     and d["name"] not in (0, 0xffffffff))
        return dict(d, pop=pop, out=out, confirmed=valid)

    rights = [descriptor(d) for d in by_kind["desc"]]
    targets = defaultdict(list)
    for s in sends:
        # The receive right may have been in transit at send time. Include such a
        # send only when sender and endpoint are tied to a copied-out descriptor.
        if ((s["pid"], s["task"]) == (pid, task) or
                ((s["pid"], s["task"]) == (-1, -1)
                 and any(d["confirmed"] and d["from"] == s["from"] and port(d) == port(s) for d in rights))):
            targets[port(s)].append(s)

    for (pid_port, gen), messages in targets.items():
        endpoint = pid_port, gen
        clients = {m["from"] for m in messages}
        desc = [d for d in rights if port(d) == endpoint and d["from"] in clients]
        item = dict(id=pid_port, gen=gen, sends=messages, descriptors=desc, hooks=[],
                    dequeues=[dict(p, out=finish(p)) for p in by_kind["pop"]
                              if port(p) == endpoint and p["from"] in clients])
        result["ports"].append(item)
        for hook in by_kind["hook"]:
            if port(hook) != endpoint or hook["set"]:
                continue
            h = dict(hook, backlog_at_install=bool(hook["ready"] and hook["q"] > 0),
                     prior_sends=[s["line"] for s in messages if s["line"] < hook["line"]],
                     transfer_lines=[d["line"] for d in desc if d["confirmed"]
                                     and d["name"] == hook["name"] and d["out"]["n"] < hook["n"]])
            h["ready_at_install"] = h.pop("ready")
            for key_name in ("ready", "activation", "active_with_servicer", "collect", "delivery"):
                h[key_name] = []
            item["hooks"].append(h)

            def matches(e):
                return (e["n"] > hook["n"] and e["cookie"] == hook["cookie"]
                        and e["name"] == hook["name"])

            knotes = [e for e in by_kind["knote"] if matches(e)]
            h["clear"] = [e for e in by_kind["clear"] if matches(e) and port(e) == endpoint]
            binds = [e for e in knotes if e["stage"] == 2 and port(e) == endpoint]
            h["bind"] = binds
            if len(binds) != 1:
                continue
            b = binds[0]
            # When a ready hook runs synchronously, the knote's watch_key is
            # still zero. Accept this only before Bind with a matching cookie.
            linked = [e for e in knotes if e["wl"] == b["wl"] and e["kq"] == b["kq"]
                      and (port(e) == endpoint or (port(e) == (0, 0) and e["n"] < b["n"]))]
            h["ready"] = [e for e in linked if e["stage"] == 1]
            h["activation"] = [e for e in linked if e["stage"] == 3]
            h["active_with_servicer"] = [e for e in h["activation"]
                                          if e["n"] > b["n"] and e["wl"] and e["enabled"]
                                          and e["active"] and e["listed"] and not e["busy"]
                                          and e["serving"] and e["thread"]]
            h["collect"] = [e for e in linked if e["stage"] == 4 and e["n"] > b["n"]]
            h["delivery"] = [e for e in by_kind["deliver"] if matches(e)
                             and e["wl"] == b["wl"] and e["n"] > b["n"]]
            if h["active_with_servicer"]:
                sample = h["active_with_servicer"][0]
                prior = [e for e in by_kind["service"] if e["wl"] == sample["wl"]
                         and e["n"] < sample["n"]]
                h["last_service"] = prior[-1] if prior else None
                h["later_workloop_events"] = [e for e in rows
                                              if e["event"] in ("service", "busy", "fault", "rebind")
                                              and e["wl"] == sample["wl"] and e["n"] > sample["n"]][:16]
    result["rejected_registrations"] = by_kind["rejected"]
    return result


def analyze(lines):
    groups = defaultdict(list)
    sends, malformed = [], []
    for index, raw in enumerate(lines, 1):
        line = PREFIX.sub("", raw.rstrip(), count=1)
        if line.startswith("v15-ipc "):
            try:
                ev = parse_event(line, index)
            except (KeyError, ValueError):
                malformed.append(index)
                continue
            groups[ev["pid"], ev["task"]].append(ev)
        elif line.startswith("ipc-send ") and " proc tccd " in line:
            m = SEND.fullmatch(line)
            if not m:
                malformed.append(index)
                continue
            fields = ("tid", "from", "size", "id", "gen", "task", "pid", "q")
            sends.append(dict(zip(fields, map(int, m.groups())), line=index))
    trustd = [summarize(pid, task, group, sends) for (pid, task), group in groups.items()]
    return {"schema": 1, "trustd": trustd, "tccd_send_count": len(sends), "malformed_lines": malformed,
            "capture_warning": bool(malformed or not trustd or not sends or
                                    any(g["ticket_gaps"] or g["limit"] or g.get("ambiguous") for g in trustd))}


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("log", type=argparse.FileType("r", encoding="utf-8", errors="replace"))
    with args.parse_args().log as stream:
        print(json.dumps(analyze(stream), indent=2))


if __name__ == "__main__":
    main()
