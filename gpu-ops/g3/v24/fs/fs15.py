#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""One run per file. Emit numeric trustd FS summaries only, never raw log excerpts."""
import argparse
import collections
import json
import re
import sys
from pathlib import Path

TS = re.compile(rb"^\d{4}-\d\d-\d\dT[\d:.]+Z\s+")
KEYS = "pid tid seq op n fd cmd req aux err host acc probe".split()
FIELDS = "pid tid op fd cmd req aux err host acc probe".split()
LIMITS = "pid tid op failed limit".split()
EVENT = re.compile(b"fs15 " + b" ".join(k.encode() + rb"=(-?\d{1,10})" for k in KEYS))
CUT = re.compile(b"fs15-cut " + b" ".join(k.encode() + rb"=(\d{1,10})" for k in LIMITS))
IDENTITY = re.compile(rb"ikernel: thread (\d{1,10}) \((\S+) pid (\d{1,10})\):")
IPC = re.compile(rb"ipc-[a-z-]+ seq \d+ tid (\d{1,10}) pid (\d{1,10}) proc (\S+) ")
V = rb"(?:0x[0-9a-f]{1,16}|[0-9]{1,20})"
CALL = re.compile(rb"\[(\d{1,10})\] (\w+)\((" + V + rb"(?:, " + V + rb"){3})\) = (errno )?(" + V + rb")")
LOCK = {7, 8, 9, 10, 90, 91, 92, 93}
SETLOCK = LOCK - {7, 92}
OPS = ("open", "close", "dup", "fcntl", "lock", "sem_timeout")
OPEN = {b"open": 1, b"open_nocancel": 1, b"open_extended": 1, b"open_dprotected_np": 1,
        b"openat": 2, b"openat_nocancel": 2, b"openat_dprotected_np": 2,
        b"guarded_open_np": 3, b"guarded_open_dprotected_np": 3}


def rows(path):
    with path.open("rb") as stream:
        for number, raw in enumerate(stream, 1):
            if len(raw) <= 8192:
                yield number, TS.sub(b"", raw, count=1).strip()


def signed(v):
    return (v + (1 << 31)) % (1 << 32) - (1 << 31)


def old_record(line, ids):
    m = CALL.fullmatch(line)
    if not m or int(m[1]) not in ids:
        return None
    tid, name = int(m[1]), m[2]
    def number(v):
        return int(v, 16 if v.startswith(b"0x") else 10)
    args = [number(v) for v in m[3].split(b", ")]
    val = number(m[5])
    err = val if m[4] else 0
    fd, cmd, req, aux = signed(args[0]), -1, -1, -1
    if name in OPEN:
        flags = args[OPEN[name]]
        op, fd, req, aux = 0, -1 if err else signed(val), flags & 3, int(bool(flags & 0x200))
    elif name in (b"close", b"close_nocancel", b"guarded_close_np"):
        op = 1
    elif name in (b"dup", b"dup2", b"dup3"):
        op, aux = 2, -1 if err else signed(val)
    elif name in (b"fcntl", b"fcntl_nocancel"):
        cmd = signed(args[1])
        op = 4 if cmd in LOCK else 3
    elif name.lstrip(b"_") in (b"semwait_signal", b"semwait_signal_nocancel") and err == 60:
        op, fd = 5, -1
    else:
        return None
    return dict(zip(FIELDS, (ids[tid], tid, op, fd, cmd, req, aux, err, -1, -1, -1)))


def classify(e):
    if e["op"] == 5:
        return "timed_wait"
    if not e["err"]:
        return "ok"
    if e["err"] == 9:
        if e["fd"] < 0 and e["op"] != 0:
            return "negative_fd"
        if e["probe"] == 9:
            return "bad_fd_at_probe"
        if e["host"] == 9 and e["cmd"] in SETLOCK:
            if (e["req"], e["acc"]) in ((3, 0), (1, 1)):
                return "lock_mode_mismatch_at_probe"
            if e["acc"] == 4:
                return "path_descriptor_at_probe"
        if e["cmd"] in (50, 102):
            return "getpath_ebadf"
        return "other_ebadf"
    if e["op"] == 4 and e["cmd"] in SETLOCK and e["host"] in (11, 13):
        return "lock_contention_possible"
    return "other_error"


def analyze(path):
    histogram = {}
    counts = collections.Counter()
    limits, names, seen = [], collections.defaultdict(set), set()
    malformed, duplicates, cuts, samples = 0, 0, 0, 0

    def add(num, item):
        key = tuple(item[k] for k in FIELDS)
        counts[OPS[item["op"]]] += 1
        group = histogram.setdefault(key, {k: item[k] for k in FIELDS})
        if "first" not in group:
            group.update(count=0, first=num, category=classify(item))
            if "seq" in item:
                group["first_seq"] = item["seq"]
        group["count"] += 1
        group["last"] = num
        if "seq" in item:
            group["last_seq"] = item["seq"]

    for num, line in rows(path):
        if line.startswith(b"fs15 "):
            m = EVENT.fullmatch(line)
            if not m:
                malformed += 1
                continue
            e = dict(zip(KEYS, map(int, m.groups())))
            if not (0 <= e["op"] < len(OPS) and 1 <= e["n"] <= 192 and e["pid"] > 0 and e["tid"] > 0):
                malformed += 1
                continue
            key = (e["pid"], e["op"], bool(e["err"]), e["n"])
            if key in seen:
                duplicates += 1
            seen.add(key)
            add(num, e)
        elif line.startswith(b"fs15-cut "):
            m = CUT.fullmatch(line)
            if not m:
                malformed += 1
                continue
            cuts += 1
            if cuts <= 32:
                limits.append(dict(zip(LIMITS, map(int, m.groups()))) | {"line": num})
        else:
            d = IDENTITY.match(line)
            row = d or IPC.match(line)
            if row:
                basename = (row[2] if d else row[3]).split(b"/")[-1]
                pid = int(row[3] if d else row[2])
                names[int(row[1])].add((pid, basename == b"trustd"))
                samples += int(d is not None and basename == b"trustd")
    source = "fs15"
    if not histogram and not cuts and not malformed:
        source = "v14_inferred"
        ids = {tid: next(iter(records))[0] for tid, records in names.items()
               if len(records) == 1 and next(iter(records))[1]}
        if ids:
            for num, line in rows(path):
                if line.startswith(b"[") and (item := old_record(line, ids)):
                    add(num, item)
    data = sorted(histogram.values(), key=lambda g: (g["op"] == 5 or not g["err"], -g["count"], g["first"]))
    # Keep error groups and long-running loops visible even when loading many libraries.
    return {"source": source, "events": sum(counts.values()), "totals": dict(counts), "op_names": OPS,
            "trustd_dump_headers": samples, "ambiguous_tid_count": sum(len(s) > 1 and any(t for _, t in s)
                                                                      for s in names.values()),
            "malformed": malformed, "duplicate_slots": duplicates, "limit_hits": cuts,
            "limits": limits, "groups_omitted": max(0, len(data) - 64), "groups": data[:64]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    try:
        result = analyze(args.log)
    except OSError as exc:
        print(json.dumps({"read_errno": exc.errno, "events": 0}))
        return 1
    print(json.dumps(result, separators=(",", ":")))
    return 0 if result["events"] else 2


if __name__ == "__main__":
    sys.exit(main())
