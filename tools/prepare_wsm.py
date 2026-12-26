#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Assemble a machine-local install tree. Do not publish guest compiler caches."""

import argparse
import hashlib
import json
import re
import shutil
import struct
import tempfile
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def checked(path):
    require(
        path.is_file() and not path.is_symlink() and path.stat().st_size <= 32 << 20,
        "missing or invalid component",
    )
    return path.read_bytes()


def check_elf(data):
    require(
        data[:6] == b"\x7fELF\x02\x01" and data[16:20] == b"\x03\x00\xb7\x00",
        "expected Linux ARM64 shared object",
    )


def check_binding(data):
    require(len(data) >= 32 and len(data) % 16 == 0, "binding length")
    tag, rev, stage, inputs, rows, count, previous, flags = struct.unpack_from("<8I", data)
    require(
        (tag, rev) == (0x31444D57, 1)
        and stage in (0, 1)
        and inputs <= 4
        and 1 <= rows <= 128
        and count <= 4096
        and len(data) == 32 + count * 16
        and previous in (0, 1)
        and flags <= 7,
        "binding ABI",
    )
    return stage, previous


def prepare(adapter, backend, cache, controls, output):
    require(not output.exists(), "choose an unused local output directory")
    require(not cache.is_symlink() and cache.is_dir(), "cache directory")
    required = controls["pairs"]
    require(isinstance(required, list) and len(required) <= 128, "bounded pair count")
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".metal-package-") as temp:
        stage = Path(temp) / "release"
        shaders = stage / "r1/shaders"
        shaders.mkdir(parents=True)
        for source, name in [(adapter, "lvp-md.so"), (backend, "r1/libmetald3d.so")]:
            code = checked(source)
            check_elf(code)
            (stage / name).write_bytes(code)
        keys = {}
        for path in sorted(cache.glob("*.dxil")):
            require(re.fullmatch("[0-9a-f]{64}", path.stem), "invalid program identifier")
            bind = checked(path.with_suffix(".bind"))
            code = checked(path)
            require(32 <= len(code) < 2 << 20 and code.startswith(b"DXBC"), "invalid shader")
            keys[path.stem] = check_binding(bind)
            (shaders / path.name).write_bytes(code)
            (shaders / (path.stem + ".bind")).write_bytes(bind)
        require(len(keys) <= 4096 and len({k[:12] for k in keys}) == len(keys), "ambiguous local keys")
        scheduling = controls.get("schedule", [])
        require(
            isinstance(scheduling, list)
            and all(v in ("segments", "resident", "memo") for v in scheduling),
            "bad scheduling flag",
        )
        rules = list(scheduling)
        for row in required:
            pair = row["pair"].split(":")
            require(len(pair) == 2 and all(re.fullmatch("[0-9a-f]{12}", v) for v in pair), "pair ID")
            for i, part in enumerate(pair):
                found = [v for k, v in keys.items() if k.startswith(part)]
                require(found == [(1 - i, 0)], "unverified stage or feedback program")
            counts = [int(row.get("min_vertices", 0)), int(row.get("min_area", 0))]
            require(0 <= counts[0] <= 8192 and 0 <= counts[1] <= 4096 * 4096, "activation bounds")
            rules.append(row["pair"] + f"/{counts[0]}/{counts[1]}")
        limits = [
            int(controls.get("compare", 4)),
            int(controls.get("min_pixels", 14000)),
            int(controls.get("max_batch", 48)),
        ]
        require(
            3 <= limits[0] <= 16 and 0 <= limits[1] <= 4096 * 4096 and 1 <= limits[2] <= 96,
            "invalid limits",
        )
        (stage / "r1/policy.txt").write_text(" ".join([*map(str, limits), *rules]) + "\n")
        entries = {
            x.relative_to(stage).as_posix(): hashlib.sha256(x.read_bytes()).hexdigest()
            for x in stage.rglob("*")
            if x.is_file()
        }
        doc = {"abi": "WSM25", "count": len(keys), "pairs": len(required), "sha256": entries}
        (stage / "manifest.json").write_text(json.dumps(doc, sort_keys=True, indent=2) + "\n")
        shutil.copytree(stage, output)
        for rel, h in entries.items():
            require(hashlib.sha256(checked(output / rel)).hexdigest() == h, "post-install mismatch")
        print("verified", output, "programs", len(keys), "qualified pairs", len(required))
        return doc


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("adapter", "backend", "cache", "controls", "output"):
        p.add_argument(arg, type=Path)
    args = p.parse_args()
    prepare(args.adapter, args.backend, args.cache, json.loads(checked(args.controls)), args.output)


if __name__ == "__main__":
    main()
