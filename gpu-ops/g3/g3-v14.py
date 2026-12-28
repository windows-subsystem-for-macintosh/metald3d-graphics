#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""MateBook WSL G3 v14 diagnostic entry: the isolated v10 copy volume and the same v11
diagnostic image, one 160 s traced round with --log ipctrace, now sampling trustd alongside
loginwindow, WindowServer and tccd. Message-body-derived kTrap lines (rcv hex dumps,
strings lines, xpc error hex) are dropped before they land on disk, so container.log
carries metadata only. `check` verifies the preconditions read-only; `run` boots the
round; `analyze LOG` re-reads a saved log."""
import argparse
import collections
import datetime
import json
import os
import plistlib
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

SOURCE = "wsm-macos-data-g3"
COPY = "wsm-macos-data-g3-v10"
TAG = "wsm-idroid:gpu-dev"
DIAG_TAG = "wsm-idroid:gpu-dev-v11-diag"
DIAG_ID = "63f4f6e9000d"
DIAG_IKERNEL_MD5 = "fc6b41b9e6da650ee7c4423ec2e492cd"
LABEL = "wsm.g3.v10"
URL = "http://127.0.0.1:8081"
TESTS = {"metalstep", "metaldev", "metaltri", "metalsurf", "metalfetch"}
SERVERS = ("loginwindow", "WindowServer", "tccd", "trustd")
ENV = ("RB_DISABLE_GPU", "CA_DISABLE_COMPUTE_BLUR", "CA_DISABLE_BACKDROP_COMPUTE",
       "CA_DISABLE_COMPUTE_COPY_BASE_MIP", "CA_DISABLE_COMPUTE_DOWNSAMPLE_BLUR")
G2 = re.compile(r"(?:^|[.\-_])g2(?:[.\-_]|$)", re.I)
TEST_CMD = re.compile(r"(?<![\w.-])(?:/usr/local/bin/)?(?:%s)(?![\w.-])" % "|".join(sorted(TESTS)))
DAEMONS = "/System/Library/LaunchDaemons/"
PROBE = "dev.wsm.window-probe"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def jobs(data, isolate=False):
    """Only change matching private G2 jobs on the disposable copy."""
    root = data / "root"
    for rel in ("root/.system-volume", "root/private/var/.data-volume"):
        require((data / rel).is_file(), f"uninitialized volume: {rel}")
    for rel in ("mac-panel", ".mac-panel-applied"):
        require((data / rel).read_text().strip() == "1280x800@128", f"unexpected {rel}")
    cache = root / "System/Library/xpc/launchd.plist"
    raw = cache.read_bytes()
    doc = plistlib.loads(raw)
    entries = doc["LaunchDaemons"]
    targets, keep = [], []
    for key, job in entries.items():
        if not isinstance(job, dict):
            continue
        label = job.get("Label", "")
        require(label != PROBE, "window probe still registered")
        if not G2.search(label):
            continue
        cmd = " ".join([job.get("Program", ""), *job.get("ProgramArguments", [])])
        if not TEST_CMD.search(cmd) or "/usr/bin/sample" in cmd or "log show" in cmd:
            keep.append(label)
            continue
        require(label.startswith(("dev.idroid.", "dev.wsm.")) and
                key == DAEMONS + label + ".plist" and "/" not in label,
                f"unexpected G2 key, review before isolating: {key}")
        f = root / key.lstrip("/")
        if f.exists():
            require(not f.is_symlink() and plistlib.loads(f.read_bytes()).get("Label") == label,
                    f"wrong on-disk label: {f}")
        targets.append(key)
    # launchd loads LaunchDaemons jobs from the on-disk plists and the cache can lag
    # behind it: the v5-era jobs (early, late, metalstep, oslog, sample) exist only as
    # plists, yet they run at every boot. Classify them with the cached jobs so clean
    # isolates the whole G2 Metal set instead of the four cache entries alone.
    orphans, orphan_keep = [], []
    for f in sorted((root / "System/Library/LaunchDaemons").glob("dev.*.plist")):
        key = DAEMONS + f.name
        if key in entries:
            continue
        try:
            job = plistlib.loads(f.read_bytes())
        except Exception:
            orphan_keep.append([key, "unparsable"])
            continue
        label = str(job.get("Label") or "")
        cmd = " ".join([str(job.get("Program") or ""), *map(str, job.get("ProgramArguments") or [])])
        if TEST_CMD.search(cmd) and "/usr/bin/sample" not in cmd and "log show" not in cmd:
            require(label == f.stem and not f.is_symlink(), f"unexpected orphan plist: {f}")
            orphans.append(key)
        else:
            orphan_keep.append([key, label])
    backup = data / ".wsm-v10-jobs"
    result = {"candidates": targets, "preserved_g2": keep,
              "orphan_candidates": orphans, "orphan_preserved": orphan_keep,
              "isolated": (backup / "done").is_file()}
    if not isolate:
        return result
    require((targets or orphans) and not backup.exists(),
            "no G2 test jobs identified or backup already present")
    backup.mkdir(mode=0o700)
    shutil.copy2(cache, backup / "launchd.plist")
    for key in targets:
        del entries[key]
        f = root / key.lstrip("/")
        if f.exists():
            f.rename(backup / f.name)
    for key in orphans:
        f = root / key.lstrip("/")
        if f.exists():
            f.rename(backup / f.name)
    fmt = plistlib.FMT_BINARY if raw.startswith(b"bplist00") else plistlib.FMT_XML
    updated = plistlib.dumps(doc, fmt=fmt, sort_keys=False)
    require(plistlib.loads(updated) == doc, "cache serialization mismatch")
    tmp = cache.with_name("launchd.plist.v10-new")
    shutil.copy2(cache, tmp)
    tmp.write_bytes(updated)
    tmp.replace(cache)
    (backup / "done").write_text(json.dumps(result, indent=2))
    return jobs(data)


def proc_snapshot(target):
    """Run inside our container. Never signal a guest PID or a reused numeric PID."""
    rows = []
    for d in sorted(Path("/proc").glob("[0-9]*")):
        try:
            name = (d / "comm").read_text().strip()
            if name not in TESTS | set(SERVERS) | {"logind"}:
                continue
            pid = int(d.name)
            row = {"pid": pid, "name": name, "threads": {}}
            rows.append(row)
            for task in (d / "task").iterdir():
                try:
                    st = (task / "stat").read_text().rsplit(")", 1)[1].split()[0]
                    row["threads"][task.name] = [st, (task / "wchan").read_text().strip()]
                except (OSError, IndexError):
                    continue
            if not target or name != target:
                continue
            row["dump"] = "skipped"
            if not hasattr(os, "pidfd_open") or not hasattr(signal, "pidfd_send_signal"):
                continue
            fd = os.pidfd_open(pid)
            try:
                status = (d / "status").read_text()
                mask = int(re.search(r"^SigCgt:\s*([0-9a-fA-F]+)", status, re.M)[1], 16)
                if ((mask & (1 << 29)) and (d / "comm").read_text().strip() == target
                        and (d / "exe").samefile("/usr/local/bin/ikernel") and signal.SIGPWR == 30):
                    signal.pidfd_send_signal(fd, 30)
                    row["dump"] = "sent"
            finally:
                os.close(fd)
        except OSError as exc:
            if target:
                print(f"snapshot skipped {d}: {exc}", file=sys.stderr)
    return rows


def inside(action):
    require(Path("/.dockerenv").exists(), "internal command requires Docker")
    if action in ("snapshot", *SERVERS):
        return proc_snapshot("" if action == "snapshot" else action)
    if action == "copy":
        src, dest = Path("/source"), Path("/data")
        require(not any(dest.iterdir()), "destination is not empty")
        jobs(src)
        size = int(subprocess.check_output(["du", "-sk", str(src)]).split()[0]) * 1024
        require(shutil.disk_usage(dest).free > size + (8 << 30), "insufficient free space for clone")
        subprocess.run(["cp", "-a", "/source/.", "/data/"], check=True)
        jobs(dest)
        (dest / ".wsm-v10-copy").write_text(SOURCE)
    if action != "audit":
        require(Path("/data/.wsm-v10-copy").read_text() == SOURCE, "not a prepared v10 copy")
    return jobs(Path("/data"), action == "isolate")


# kernel/trap.cpp prints six argument registers on entry, only four on return.
CALL = re.compile(r"\[(\d+)\] (>?\s*)(?:mach )?(\w+)\(([^)]*)\)(.*)")
DUMP = re.compile(r"ikernel: thread (\d+) \((.*) pid (\d+)\): (running|in a call) pc (\w+) lr (\w+) x16 (-?\d+) x0 (\w+) x1 (\w+) x2 (\w+)")
SELECTOR = re.compile(r"IOConnectCall IOMobileFramebufferShim type \d+ selector (\d+) ")


def decode(args):
    _, opts, _, ports, mid, receive = args
    send, recv = bool(opts & 1), bool(opts & 2)
    out = {"op": ("send+receive" if recv else "send") if send else ("receive" if recv else "other"),
           "options": hex(opts), "vector": bool(opts & (1 << 32))}
    if send:
        out.update(remote=hex(ports & 0xffffffff), local=hex(ports >> 32), msg_id=hex(mid >> 32),
                   send_timeout_flag=bool(opts & 0x10))
    if recv:
        out["receive_name"] = hex(receive >> 32)
        out["receive_timeout_flag"] = bool(opts & 0x100)
    return out


IPC_RE = re.compile(r"\b(ipc-[a-z]+(?:-[a-z]+)*)\b")
FOCUS = "loginwindow"


def ipc_analysis(lines):
    """v11: the bounded --log ipctrace correlation records, keyed by container.log line
    number. Request chains follow message IDs; kobject paths follow their sequence number.
    Numbers from earlier rounds locate history only; nothing here hardcodes them."""
    recs, counts = [], collections.Counter()
    for n, line in enumerate(lines, 1):
        m = IPC_RE.search(line)
        if m:
            counts[m.group(1)] += 1
            recs.append({"line": n, "kind": m.group(1), "text": line.rstrip()[:240]})

    def fv(text, name):
        m = re.search(r"(?<![\w-])" + re.escape(name) + r" (\S+)", text)
        return m.group(1) if m else None

    def pick(*kinds):
        return [r for r in recs if r["kind"] in kinds]

    chains = []
    for s in pick("ipc-send"):
        if fv(s["text"], "proc") != FOCUS:
            continue
        msg = fv(s["text"], "msg")
        chains.append({
            "send": s,
            "enqueued": [r for r in pick("ipc-enq", "ipc-enq-dead") if fv(r["text"], "msg") == msg],
            "dequeued": [r for r in pick("ipc-rcv", "ipc-rcv-big", "ipc-rcv-drop") if fv(r["text"], "msg") == msg],
            "loginwindow_receives_after": [r for r in pick("ipc-rcv")
                                           if fv(r["text"], "proc") == FOCUS and r["line"] > s["line"]][:40],
        })
    ko = {}
    for r in pick("ipc-kobj-enter", "ipc-kobj-exit", "ipc-kobj-parse-fail"):
        ko.setdefault(fv(r["text"], "seq"), {})[r["kind"]] = r
    kobj_unpaired = [{"seq": k, "records": v} for k, v in ko.items() if "ipc-kobj-exit" not in v]
    task_map = {}
    for r in pick("ipc-send"):
        t, p = fv(r["text"], "recv-task"), fv(r["text"], "recv-pid")
        if t is not None and t != "-1":
            task_map[t] = p
    return {"counts": dict(counts), "records": recs, "loginwindow_chains": chains,
            "kobj_unpaired": kobj_unpaired, "task_map": task_map}


def analyze(lines):
    lines = list(lines)
    pending, samples, counts = {}, [], collections.Counter()
    matched = collections.Counter()
    totals = collections.Counter()
    for n, line in enumerate(lines, 1):
        m = SELECTOR.search(line)
        if m:
            counts[m[1]] += 1
        if "given with timestamps" in line and "frame info: swap " in line:
            totals["parsed_swap_end"] += 1
        m = CALL.search(line)
        if m:
            tid, arrow, name, words, suffix = m.groups()
            if not arrow.strip() and not suffix.startswith((" = ", " -> ")):
                continue
            old = pending.pop(tid, None)
            if name != "mach_msg2_trap":
                continue
            try:
                args = tuple(int(v.strip(), 0) for v in words.split(","))
            except ValueError:
                totals["bad_calls"] += 1
                continue
            if arrow.strip() and len(args) == 6:
                totals["mach_entries"] += 1
                pending[tid] = n, args
            elif old and old[1][:4] == args:
                totals["paired_returns"] += 1
            continue
        m = DUMP.search(line)
        if not m or Path(m[2]).name not in SERVERS:
            continue
        tid, program, guest, state, pc, lr, x16, *regs = m.groups()
        row = {"line": n, "time": line.split()[0], "program": Path(program).name, "guest_pid": guest, "tid": tid,
               "state": state, "pc": pc, "lr": lr, "x16": int(x16)}
        old = pending.get(tid)
        if state == "in a call" and int(x16) == -47 and old and old[1][:3] == tuple(int(x, 0) for x in regs):
            row.update(entry_line=old[0], **decode(old[1]))
            matched[(row["program"], guest, tid, old[0])] += 1
        samples.append(row)
    repeated = [dict(program=p, guest_pid=g, tid=t, entry_line=e, samples=k)
                for (p, g, t, e), k in matched.items() if k >= 2]
    tail = [dict(tid=t, entry_line=n, **decode(a)) for t, (n, a) in pending.items()]
    return {"iomfb_logged": dict(counts), "events": dict(totals), "repeated_mach_entries": repeated,
            "last_unpaired_at_cutoff": tail, "snapshots": samples,
            "ipc": ipc_analysis(lines),
            "note": "Check capture coverage before interpreting absent selectors. Port names are task-local. Unpaired calls at cutoff and repeated waits alone do not prove deadlock."}


def docker(*args, payload=None):
    return subprocess.run(["docker", *args], input=payload, stdout=subprocess.PIPE,
                          check=True, text=True).stdout.strip()


def mounted(volume, readonly=True, dest="/data"):
    return ["--mount", f"type=volume,src={volume},dst={dest},volume-nocopy" + (",readonly" if readonly else "")]


def check_idle(vol):
    docker("volume", "inspect", vol)
    owners = docker("ps", "--filter", "volume=" + vol, "--format", "{{.Names}}")
    require(not owners, f"{vol} in use by {owners}")


def helper(image, action):
    vol = SOURCE if action == "audit" else COPY
    mounts = mounted(vol, action not in ("copy", "isolate"))
    if action == "copy":
        mounts += mounted(SOURCE, True, "/source")
    return json.loads(docker("run", "--rm", "-i", "--pull=never", "--entrypoint", "python3",
                             *mounts, image, "-", "_inside", action, payload=Path(__file__).read_text()))


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# v14: kTrap lines derived from message bodies are dropped before they land on disk.
# Kept verbatim: ipc/ipctrace records, kEnter traces, workloop/knote metadata
# (wl/kev/port-ready/workq/thread-port lines) and the --only stack dumps.
BODY_DROP = re.compile(rb"^\d{4}-\d{2}-\d{2}T[\d:.]+Z\s+(rcv id \d+ size \d+:|strings:\s|xpc\s[0-9a-f]*$)")


def pipe_filtered(src, dst, dropped):
    tail = b""
    try:
        while True:
            chunk = src.read(1 << 16)
            if not chunk:
                break
            tail += chunk
            lines = tail.split(b"\n")
            tail = lines.pop()
            for ln in lines:
                if BODY_DROP.match(ln):
                    dropped[0] += 1
                    continue
                dst.write(ln + b"\n")
            dst.flush()
        if tail:
            if BODY_DROP.match(tail):
                dropped[0] += 1
            else:
                dst.write(tail + b"\n")
            dst.flush()
    except (OSError, ValueError):
        pass


def collect(cid, folder, trace):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    # Alternate the four processes, leaving room for each signal handler to finish.
    schedule = [(30, "snapshot"), (50, "loginwindow"), (60, "WindowServer"), (70, "tccd"),
                (80, "trustd"), (110, "loginwindow"), (120, "WindowServer"), (130, "tccd"),
                (140, "trustd"), (150, "snapshot")]
    if not trace:
        schedule = [(30, "snapshot"), (145, "snapshot"), (275, "snapshot")]
    start = time.monotonic()
    seen = set()
    server_ids = {s: set() for s in SERVERS}
    sent = collections.Counter()
    first = False
    with (folder / "timeline.jsonl").open("w") as log:
        while (elapsed := int(time.monotonic() - start)) < (160 if trace else 300):
            require(docker("inspect", "-f", "{{.State.Running}}", cid) == "true", "container exited")
            event = {"t": elapsed}
            if schedule and elapsed >= schedule[0][0]:
                _, target = schedule.pop(0)
                rows = json.loads(docker("exec", "-i", cid, "python3", "-", "_inside", target,
                                         payload=Path(__file__).read_text()))
                event["processes"] = rows
                event["target"] = target
                seen.update(r["name"] for r in rows)
                for row in rows:
                    if row["name"] in server_ids:
                        server_ids[row["name"]].add(row["pid"])
                    if row.get("dump") == "sent":
                        sent[row["name"]] += 1
            try:
                with opener.open(URL + "/api/status", timeout=3) as response:
                    s = event["panel"] = json.load(response)
                if (not first and s["connected"] and s["power"] and min(s["width"], s["height"], s["frames"]) > 0):
                    with opener.open(URL + "/frame.jpg", timeout=4) as response:
                        jpg = response.read()
                    if jpg.startswith(b"\xff\xd8\xff") and jpg.endswith(b"\xff\xd9"):
                        (folder / "first.jpg").write_bytes(jpg)
                        first = True
                        print("First JPEG. Check the login UI at", URL, flush=True)
            except (OSError, ValueError, KeyError) as exc:
                event["panel_error"] = str(exc)
            print(json.dumps(event), file=log, flush=True)
            time.sleep(4)
    return first, sorted(seen & TESTS), {s: sorted(ids) for s, ids in server_ids.items()}, dict(sent)


def boot(mode, image):
    trace = True
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    name = f"wsm-g3-v14-{mode}-{stamp}"
    folder = Path.home() / "wsm/logs" / name
    folder.mkdir(parents=True)
    print("Logs:", folder, flush=True)
    flags = "--log frames,enter,trap,missing,ipctrace --only loginwindow,WindowServer,tccd,trustd"
    flags += "".join(" --system-env " + key + "=1" for key in ENV)
    env = ["WSM_PROFILE=macos", "WSM_GPU=lavapipe", "WSM_SURFACE_RAM=0",
           "WSM_PANEL=1280x800@128", "IDROID_REFRESH=15", "IDROID_ARGS=" + flags]
    save(folder / "config.json", dict(image=image, volume=COPY, env=env))
    cid = docker("run", "-d", "--pull=never", "--restart=no", "--name", name,
                 "--platform", "linux/arm64", "--security-opt", "seccomp=unconfined",
                 "--log-driver", "json-file", "--log-opt", "max-size=64m", "--log-opt", "max-file=3",
                 *[v for item in env for v in ("-e", item)], *mounted(COPY, False),
                 "-p", "127.0.0.1:8081:8080", image)
    log = folder / "container.log"
    dropped = [0]
    pump = None
    try:
        with log.open("wb") as f, subprocess.Popen(["docker", "logs", "-f", "--timestamps", cid],
                                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as logger:
            pump = threading.Thread(target=pipe_filtered, args=(logger.stdout, f, dropped), daemon=True)
            pump.start()
            try:
                first, tests, server_ids, sent = collect(cid, folder, trace)
                require(logger.poll() is None, "container log stream ended early")
            finally:
                if logger.poll() is None:
                    logger.terminate()
                if pump is not None:
                    pump.join(timeout=15)
    finally:
        docker("stop", "-t", "15", cid)
    with log.open(errors="replace") as stream:
        report = analyze(stream)
    report.update(first_jpeg=first, observed_tests=tests, container_pids=server_ids, dumps_sent=sent)
    report["body_lines_dropped"] = dropped[0]
    save(folder / "report.json", report)
    print(json.dumps({k: v for k, v in report.items()
                      if k not in ("snapshots", "last_unpaired_at_cutoff", "ipc")}, indent=2))
    require(all(len(ids) == 1 for ids in server_ids.values()),
            "server absent or multiple PIDs observed; check timeline before interpreting waits")
    require(not tests, "old G2 test processes observed on the isolated volume")
    if trace:
        require(report["events"].get("mach_entries") and report["iomfb_logged"],
                "trace missing Mach entries or IOMFB startup calls")
        for proc in SERVERS:
            main_tid = str(server_ids[proc][0])
            require(sent.get(proc) == 2 and
                    sum(r["program"] == proc and r["tid"] == main_tid for r in report["snapshots"]) >= 2,
                    f"missing stack evidence for {proc}; check timeline.jsonl and container.log")
    return 0 if first else 2


def experiment(mode):
    return boot(mode, preflight())


def preflight():
    """v11 preconditions, read-only: the diagnostic image by explicit ID and ikernel
    content, the untouched v10 baseline tag, and the copy volume still in its v10
    isolated state (the prepare/control/clean rounds are not repeated)."""
    diag = docker("image", "inspect", "-f", "{{.Id}}", DIAG_TAG)
    require(diag.startswith("sha256:" + DIAG_ID),
            f"expected diagnostic image {DIAG_ID} ({DIAG_TAG}), got {diag}")
    base = docker("image", "inspect", "-f", "{{.Id}}", TAG)
    require(base.startswith("sha256:a18566f44fca"), f"v10 baseline image changed: {base}")
    kmd5 = docker("run", "--rm", "--pull=never", "--entrypoint", "md5sum", DIAG_TAG,
                  "/usr/local/bin/ikernel").split()[0]
    require(kmd5 == DIAG_IKERNEL_MD5, f"diagnostic ikernel mismatch: {kmd5}")
    check_idle(COPY)
    desc = json.loads(docker("volume", "inspect", COPY))[0]
    require((desc.get("Labels") or {}).get(LABEL) == SOURCE, "refusing unrelated volume")
    info = helper(diag, "check")
    require(info["isolated"] and not info["candidates"] and not info["orphan_candidates"],
            "volume is not in the v10 isolated state")
    return diag


def main():
    os.umask(0o077)
    if sys.argv[1:2] == ["_inside"]:
        print(json.dumps(inside(sys.argv[2])))
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["check", "run", "analyze"])
    parser.add_argument("log", nargs="?", help="container.log for offline analyze")
    opt = parser.parse_args()
    if opt.mode == "analyze":
        require(opt.log, "provide container.log")
        with open(opt.log, errors="replace") as f:
            print(json.dumps(analyze(f), indent=2))
        return 0
    if opt.mode == "check":
        diag = preflight()
        print(json.dumps({"diagnostic_image": diag, "volume": COPY, "isolated": True}, indent=2), flush=True)
        return 0
    return experiment(opt.mode)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        print("G3 v11:", exc, file=sys.stderr)
        sys.exit(1)
