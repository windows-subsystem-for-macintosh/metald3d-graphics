#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package the verified G2 replay, its shaders, and corresponding Git source for Windows."""

import argparse
import hashlib
import io
import json
import struct
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
LAUNCH = """@echo off
setlocal
pushd "%~dp0" || exit /b 2
echo MetalD3D - Adreno hardware replay. No WSM session or driver install required.
.\\metald3d-replay.exe shaders Adreno
set "rc=%errorlevel%"
popd
if not "%rc%"=="0" echo Replay failed: %rc%
if /i not "%~1"=="--batch" pause
exit /b %rc%
"""


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


MACHINES = {"x64": 0x8664, "arm64": 0xAA64}


def check_pe(data, arch):
    if len(data) < 64 or data[:2] != b"MZ":
        raise ValueError("expected a PE executable")
    off = struct.unpack_from("<I", data, 60)[0]
    if off < 64 or off + 26 > len(data) or data[off : off + 4] != b"PE\0\0":
        raise ValueError("invalid PE header")
    machine, sections = struct.unpack_from("<HH", data, off + 4)
    optional_size, flags, magic = struct.unpack_from("<HHH", data, off + 20)
    if machine != MACHINES[arch]:
        raise ValueError("expected a Windows " + arch + " executable")
    end = off + 24 + optional_size + sections * 40
    if not sections or optional_size < 112 or end > len(data) or magic != 0x20B:
        raise ValueError("invalid PE32+ layout")
    if not (flags & 2) or flags & 0x2000:
        raise ValueError("expected an executable, not a DLL or object file")


def collect(arch):
    if git("status", "--porcelain", "--untracked-files=normal").strip():
        raise ValueError("commit changes first so that the archive contains the matching source")
    revision = git("rev-parse", "HEAD").decode().strip()
    shaders = ROOT / "build" / "shaders"
    reference = json.loads((ROOT / "evidence" / "manifest.json").read_bytes())
    if json.loads((shaders / "manifest.json").read_bytes()) != reference:
        raise ValueError("not the complete reference manifest")
    subprocess.run(
        [sys.executable, ROOT / "tools" / "check_evidence.py", "--artifacts", shaders], check=True
    )
    bindir = ROOT / ("build/arm64" if arch == "arm64" else "build")
    exe = (bindir / "metald3d-replay.exe").read_bytes()
    check_pe(exe, arch)
    files = {
        "metald3d-replay.exe": exe,
        "Run-Adreno.cmd": LAUNCH.replace("\n", "\r\n").encode("ascii"),
        "ARCH.txt": ("windows-" + arch + "\n").encode("ascii"),
        "REVISION.txt": (revision + "\n").encode("ascii"),
        "shaders/manifest.json": (shaders / "manifest.json").read_bytes(),
    }
    for entry in reference["translated"]:
        for ext in ("dxil", "hlsl"):
            name = entry["name"] + "." + ext
            files["shaders/" + name] = (shaders / name).read_bytes()
    with ZipFile(io.BytesIO(git("archive", "--format=zip", revision))) as source:
        for name in source.namelist():
            if not name.endswith("/"):
                files["source/" + name] = source.read(name)
    files["SHA256SUMS.txt"] = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(files.items())
    ).encode("utf-8")
    return files


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path, help="new zip path (will not overwrite)")
    ap.add_argument("--arch", choices=tuple(MACHINES), default="x64")
    args = ap.parse_args()
    files = collect(args.arch)
    with ZipFile(args.output, "x") as archive:
        for name, data in sorted(files.items()):
            info = ZipInfo("MetalD3D/" + name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(args.output) as archive:
        if len(archive.namelist()) != len(files) or any(
            archive.read("MetalD3D/" + name) != data for name, data in files.items()
        ):
            raise ValueError("archive verification failed")
    print(hashlib.sha256(args.output.read_bytes()).hexdigest(), args.output, len(files), "files")


if __name__ == "__main__":
    main()
