#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional, bounded on-device compiler for one WSM session. No sockets or downloaded code.
The WSL process reads only renderer-issued, fixed-size IDs. Inputs are compiler IR, never
arbitrary HLSL from a page or filesystem paths supplied by a guest.
"""

import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import subprocess as sp
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from metald3d.wsm.cache import BinaryCache
from metald3d.wsm.compile import Compiler, Refusal

DXC = "1.10.2611.19"
PIN = {
    "dxc.exe": "9581432a05fb7c9402597220c5b7d2044d2cf1b1ec174db70e0a8a9927d9a80d",
    "dxcompiler.dll": "679d7e3c1e47d52f7c15937e764f33bfeb10b871e4d42a188dc460ef57346d0b",
    "dxil.dll": "4edb4040d96ecfb49a8bd5c208f04145142f847739f836e03903735fd9ae1f42",
}
REQUEST = re.compile(r"^\S+ md3d want rev=([1-9][0-9]{0,3}) vs=([0-9a-f]{64}) ps=([0-9a-f]{64})$")
READ = r"""
import os,stat,sys,json,base64,re
dirfd=os.open('/tmp/md-ir',os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY)
items=[]
for name in sys.argv[1:]:
    if not re.fullmatch('[0-9a-f]{64}',name):raise ValueError()
    fd=os.open(name+'.nir',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=dirfd)
    st=os.fstat(fd)
    if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or not 0<st.st_size<=180000:
        os.close(fd);items.append(None);continue
    with os.fdopen(fd,'rb') as f: raw=f.read(st.st_size)
    if len(raw)!=st.st_size:raise ValueError()
    items.append(base64.b64encode(raw).decode())
print(json.dumps(items))
"""


def require(b, error):
    if not b:
        raise ValueError(error)


def write_once(path, data):
    if path.exists():
        require(not path.is_symlink() and path.read_bytes() == data, "cache conflict")
        return
    part = path.with_name(path.name + ".tmp-" + secrets.token_hex(4))
    with part.open("xb") as f:
        f.write(data)
    part.replace(path)


def check_compiler(root):
    require(root.is_absolute() and root == root.resolve(), "compiler root")
    for name, h in PIN.items():
        p = root / name
        require(
            p.is_file()
            and not p.is_symlink()
            and p.stat().st_size < 64 << 20
            and hashlib.sha256(p.read_bytes()).hexdigest() == h,
            "DXC integrity",
        )
    return root / "dxc.exe"


def run_dxc(root, text, profile):
    require(
        profile in ["vs_6_0", "ps_6_0"] and text.isascii() and len(text) <= 512000 and "#" not in text,
        "generated shader",
    )
    with tempfile.TemporaryDirectory(prefix="mdc-", dir=root.parent) as d:
        path = Path(d)
        src = path / "generated.hlsl"
        dst = path / "generated.dxil"
        src.write_text(text, encoding="ascii")
        win = sp.check_output(["wslpath", "-w", str(path)], timeout=5, text=True).strip()
        process = sp.run(
            [
                str(root / "dxc.exe"),
                "-T",
                profile,
                "-E",
                "main",
                "-Ges",
                "-Gis",
                "-O3",
                "-Qstrip_debug",
                "-Qstrip_reflect",
                "-Fo",
                win + "\\generated.dxil",
                win + "\\generated.hlsl",
            ],
            cwd=root,
            timeout=20,
            check=False,
            stdin=sp.DEVNULL,
            stdout=sp.DEVNULL,
            stderr=sp.DEVNULL,
        )
        require(
            process.returncode == 0
            and dst.is_file()
            and not dst.is_symlink()
            and dst.stat().st_size <= 2 << 20,
            "compile",
        )
        code = dst.read_bytes()
        require(code.startswith(b"DXBC") and len(code) >= 32, "DXIL")
        return code


class Worker:
    def __init__(self, folder, compiler):
        self.folder = folder
        self.compiler = compiler
        check_compiler(compiler)
        self.md = folder / "md"
        self.state = json.loads((folder / "status.json").read_bytes())
        st = self.state
        self.cid = st["container"]
        info = json.loads(sp.check_output(["docker", "inspect", self.cid], timeout=8))[0]
        require(
            st["phase"] == "boot"
            and st["renderer"] in ("training", "adaptive")
            and not st["stopped"]
            and st["run"] == folder.name
            and info["State"]["Running"]
            and info["Name"] == "/" + st["run"]
            and info["Image"] == st["image"]
            and info["Id"] == self.cid,
            "session identity",
        )
        require(
            self.md.resolve() == self.md
            and any(
                m["Source"] == str(self.md) and not m["RW"] and m["Destination"] == "/opt/wsm/md"
                for m in info["Mounts"]
            ),
            "private renderer",
        )
        # Cache hits omit compilation, but never bypass the fresh on-device
        # shadow comparisons. This directory is not mounted in the guest.
        code = Path(__file__).resolve().parents[1] / "src/metald3d/wsm/compile.py"
        version = hashlib.sha256(Path(__file__).read_bytes() + code.read_bytes()).hexdigest()
        self.cache = BinaryCache(
            folder.parent.parent / "metald3d-cache", version + st["image"] + st["volume"]
        )
        self.seen = set()

    def translate(self, rev, vs, ps):
        require(
            re.fullmatch(r"[1-9][0-9]{0,3}", rev)
            and all(re.fullmatch("[0-9a-f]{64}", k) for k in (vs, ps)),
            "request",
        )
        if (self.md / "revision").read_text().strip() != rev:
            return
        key = vs + "-" + ps
        dest = self.md / ("r" + rev)
        bank = dest / "shaders"
        ready = dest / "ready"
        ready.mkdir(mode=0o700, exist_ok=True)
        require(all(p.is_dir() and p == p.resolve() for p in (dest, bank, ready)), "cache path")
        if any((ready / (key + suffix)).exists() for suffix in [".ok", ".no"]):
            return
        missing = [k for k in (vs, ps) if not (bank / (k + ".bind")).is_file()]
        rc = "ok"
        reason = None
        hits = 0
        start = time.monotonic()
        try:
            produced = []
            uncached = []
            for k in missing:
                record = self.cache.get(k, k == vs)
                if record is None:
                    uncached.append(k)
                else:
                    produced.append((k, *record))
            hits = len(produced)
            values = []
            missing = uncached
            if missing:
                output = sp.check_output(
                    ["docker", "exec", "-i", self.cid, "python3", "-I", "-B", "-", *missing],
                    input=READ.encode(),
                    stderr=sp.DEVNULL,
                    timeout=9,
                )
                values = json.loads(output)
                require(len(values) == len(missing), "IR count")
            for k, encoded in zip(missing, values):
                require(isinstance(encoded, str), "IR budget")
                raw = base64.b64decode(encoded, validate=True)
                require(0 < len(raw) <= 180000 and raw.isascii(), "IR size")
                c = Compiler(raw.decode("ascii"))
                require(c.vs == (k == vs), "stage")
                text, bind = c.lower()
                require(not c.binding.subpass, "input attachment")
                binary = run_dxc(self.compiler, text, "vs_6_0" if c.vs else "ps_6_0")
                self.cache.put(k, k == vs, binary, bind)
                produced.append((k, binary, bind))
            for k, binary, bind in produced:
                write_once(bank / (k + ".dxil"), binary)
                write_once(bank / (k + ".bind"), bind)
            require(
                all((bank / (k + suffix)).is_file() for k in (vs, ps) for suffix in (".bind", ".dxil")),
                "publication",
            )
        except (
            Refusal,
            ValueError,
            LookupError,
            RecursionError,
            ArithmeticError,
            OSError,
            sp.SubprocessError,
        ) as exc:
            rc = "no"
            reason = type(exc).__name__
            if str(exc) in (
                "IR budget",
                "input attachment",
                "compile",
                "DXIL",
                "non-color output",
                "IR size",
                "stage",
            ):
                reason = str(exc)
        write_once(ready / (key + "." + rc), b"MD1\n")
        row = {
            "revision": int(rev),
            "vs": vs[:12],
            "ps": ps[:12],
            "compiled": len(missing) if rc == "ok" else 0,
            "cached": hits if rc == "ok" else 0,
            "result": rc,
            "reason": reason,
            "ms": round((time.monotonic() - start) * 1000, 2),
        }
        with (self.folder / "live-compiler.jsonl").open("a") as f:
            print(json.dumps(row), file=f)
        print(json.dumps(row), flush=True)

    def serve(self, seconds):
        deadline = time.monotonic() + seconds
        with (self.folder / "render.log").open("r", encoding="ascii") as inp:
            while time.monotonic() < deadline and len(self.seen) < 96:
                line = inp.readline(4096)
                if not line:
                    if not seconds or (self.folder / "stop-compiler").exists():
                        return
                    time.sleep(0.12)
                    continue
                hit = REQUEST.fullmatch(line.strip())
                if not hit or hit.groups() in self.seen:
                    continue
                self.seen.add(hit.groups())
                self.translate(*hit.groups())

    def once(self):
        for line in (self.folder / "render.log").read_text("ascii").splitlines():
            hit = REQUEST.fullmatch(line)
            if hit and len(self.seen) < 96 and hit.groups() not in self.seen:
                self.seen.add(hit.groups())
                self.translate(*hit.groups())


def main():
    os.umask(0o077)
    ap = argparse.ArgumentParser()
    ap.add_argument("session", type=Path)
    ap.add_argument("--compiler", type=Path, required=True)
    ap.add_argument("--seconds", type=int, default=0)
    args = ap.parse_args()
    d = args.session
    require(
        0 <= args.seconds <= 1850
        and d == d.resolve()
        and d.parent == Path.home() / "wsm/logs"
        and re.fullmatch("wsm-g3-v25-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}", d.name),
        "bounds",
    )
    worker = Worker(d, args.compiler)
    if args.seconds:
        worker.serve(args.seconds)
    else:
        worker.once()


if __name__ == "__main__":
    main()
