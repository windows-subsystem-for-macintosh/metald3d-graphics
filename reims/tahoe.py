#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local Tahoe x86-64 guest Metal buffer-blit probe. No window or software path."""

import contextlib
import fcntl
import os
import platform
import plistlib
import re
import resource
import subprocess as sp
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if not os.environ.get("WSM_TAHOE_ROOT"):
    sys.exit("Set WSM_TAHOE_ROOT to your prepared Tahoe directory in WSL (see reims/README.md).")
ROOT = Path(os.environ["WSM_TAHOE_ROOT"]).expanduser().resolve()
GUEST = ROOT / "guest/root"
KERNEL = ROOT / "md-x64/kernel-build/ikernel"
REIMS = GUEST / "System/Library/Extensions/reims-graphics.bundle/Contents"
RESULTS = HERE / "log"


@contextlib.contextmanager
def host(work):
    log = RESULTS / "probe-host.log"
    endpoint = work / "gpu.sock"
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(Path.home()),
        "LANG": "C",
        "WSM_PROFILE": "macos",
        "XDG_RUNTIME_DIR": str(work),
        "XDG_CACHE_HOME": str(work),
    }
    with log.open("wb") as out:
        h = sp.Popen(
            [HERE / "build/gpu-host", "--surface-ram", "0", endpoint],
            env=env,
            stdin=sp.DEVNULL,
            stdout=out,
            stderr=sp.STDOUT,
            start_new_session=True,
        )
        try:
            deadline = time.monotonic() + 25
            while h.poll() is None and time.monotonic() < deadline:
                if endpoint.is_socket() and b"listening on " in log.read_bytes():
                    print("GPU Host: Reims D3D12 ready.", flush=True)
                    yield h, endpoint
                    return
                time.sleep(0.05)
            raise RuntimeError(f"GPU Host startup failed: rc={h.poll()}; see {log}")
        finally:
            if h.poll() is None:
                h.terminate()
                try:
                    h.wait(4)
                except sp.TimeoutExpired:
                    h.kill()
                    h.wait()


def boot(work, h, endpoint, copy):
    namespace = [
        "unshare",
        "-Urnpf",
        "--mount-proc",
        "--propagation",
        "private",
        "--kill-child=KILL",
        "--",
    ]
    args = [
        KERNEL,
        "--root",
        GUEST,
        "--scratch",
        ROOT / "guest/run",
        "--gpu",
        endpoint,
        "--panel-port",
        "0",
        "--panel-socket",
        work / "panel.sock",
        "--panel",
        "1280x800@128",
        "--refresh",
        "60",
        "--log",
        "load,missing,frames",
        "/usr/local/bin/wsm-metal",
    ]
    log = RESULTS / "probe.err"
    if copy:
        # The original file remains unchanged. The test mount is private to
        # this unprivileged namespace, and disappears when the probe exits.
        custom = HERE / "build/probe/wsm-metal"
        if not custom.is_file():
            raise RuntimeError("Build tests/metal.c first (build.sh)")
        namespace += [
            "sh",
            "-ec",
            'mount --bind "$1" "$2"; shift 2; exec "$@"',
            "test",
            custom,
            GUEST / "usr/local/bin/wsm-metal",
        ]
    args = namespace + args
    for _ in range(12):
        with log.open("wb") as out:
            p = sp.Popen(
                args,
                env={"PATH": "/usr/bin:/bin", "LANG": "C"},
                stdin=sp.DEVNULL,
                stderr=out,
                start_new_session=True,
            )
            try:
                deadline = time.monotonic() + 25
                while p.poll() is None:
                    if h.poll() is not None:
                        raise RuntimeError(f"GPU Host stopped: {h.returncode}")
                    if time.monotonic() > deadline:
                        raise RuntimeError(f"Guest timeout; see {log}")
                    time.sleep(0.05)
            finally:
                if p.poll() is None:
                    p.kill()
                p.wait()
        if b"Intel cache address conflict" not in log.read_bytes():
            return p.returncode
    raise RuntimeError("Guest shared cache could not be mapped.")


def main():
    copy = sys.argv[1:] == ["--metal-copy-check"]
    if not copy and sys.argv[1:] != ["--metal-check"]:
        print("Usage: python3 -B tahoe.py --metal-check | --metal-copy-check", file=sys.stderr)
        return 2
    if platform.machine() != "x86_64" or not os.getuid():
        raise RuntimeError("Expected unprivileged x86_64 WSL")
    ver = plistlib.loads((GUEST / "System/Library/CoreServices/SystemVersion.plist").read_bytes())
    if ver["ProductBuildVersion"] != "25G83":
        raise RuntimeError("Wrong guest build")
    if (
        not (REIMS / "Resources/wire-version-3").is_file()
        or not (REIMS / "MacOS/reims-graphics").is_file()
    ):
        raise RuntimeError("Missing wire 3 Reims bundle")
    os.umask(0o077)
    os.chdir(ROOT)
    RESULTS.mkdir(exist_ok=True)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    print(
        "Tahoe", ver["ProductVersion"], ver["ProductBuildVersion"], "x86_64 (WSL ikernel).", flush=True
    )
    with open("guest/run.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            work = Path(tmp)
            with host(work) as (h, endpoint):
                rc = boot(work, h, endpoint, copy)
                maps = Path(f"/proc/{h.pid}/maps").read_text()
                libs = sorted({line.split()[-1] for line in maps.splitlines() if ".so" in line})
                (RESULTS / "modules.txt").write_text("".join(s + "\n" for s in libs))
                print("Guest stopped:", rc, RESULTS / "probe.err")
                if rc:
                    return rc
                if any(
                    x in maps.lower()
                    for x in ("libvulkan", "lvp-compose", "libllvm", "libgallium", "libmesa")
                ):
                    raise RuntimeError("Unexpected host graphics module")
                if "libd3d12.so" not in maps or "libdxcore.so" not in maps:
                    raise RuntimeError("Missing D3D12 or DXCore")
                trace = (RESULTS / "probe-host.log").read_text()
                observed = re.findall(
                    r"op=(\w+) bytes=(\d+) first=(0x\w+) fence=(\d+) completed=(\d+)", trace
                )
                expected = (
                    [
                        ("ClearUnorderedAccessViewUint", "1003", "0xa7", "1", "1"),
                        ("CopyBufferRegion", "3073", "0xc2", "2", "2"),
                    ]
                    if copy
                    else [("ClearUnorderedAccessViewUint", "4096", "0x5a", "1", "1")]
                )
                if observed != expected or "complete=true" not in trace or "complete=false" in trace:
                    raise RuntimeError("Guest returned without a completed native fill")
                for line in trace.splitlines():
                    if line.startswith("reims-d3d12:") and "control=" not in line:
                        print(line)
                print("PASS: D3D12 host modules and completed GPU blits")
                return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError) as error:
        print("STOP:", error, file=sys.stderr)
        sys.exit(11)
