#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross-check the committed lists, DXC outputs, hardware replay, and (optionally) a local build."""

import argparse
import hashlib
import json
import re
from pathlib import Path


def require(test, msg):
    if not test:
        raise ValueError(msg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--artifacts", type=Path, help="also verify a local tree made with the exact compiler versions"
    )
    args = ap.parse_args()
    data = Path(__file__).resolve().parents[1] / "evidence"
    doc = json.loads((data / "manifest.json").read_bytes())
    require(not doc["refused"], "unexpected refused entries")
    outputs = {e["name"]: e for e in doc["translated"]}
    require(len(outputs) == len(doc["translated"]), "duplicate manifest entry")
    compiled = {}
    for line in (data / "dxc.txt").read_text().splitlines():
        name, profile, digest = line.split()
        require(name not in compiled, "duplicate compiler record")
        require(
            profile == outputs[name]["profile"] and re.fullmatch("[0-9A-Fa-f]{64}", digest),
            "invalid profile or digest",
        )
        compiled[name] = digest.lower()
    logs = []
    for log in ("adreno.txt", "adreno-windows-x64.txt", "adreno-windows-arm64.txt"):
        replay = (data / log).read_text()
        logs.append(replay.split("PASS submissions=", 1)[0])
        entries = re.search(r"^entries=(\d+) (.+)$", replay, re.MULTILINE)
        require(entries is not None and int(entries[1]) == len(outputs) == 23, "entry count")
        require(len(entries[2].split()) == 23, "duplicate hardware entry")
        require(set(compiled) == set(outputs) == set(entries[2].split()), "entry sets differ")
        require("hardware=1" in replay and "Adreno" in replay, "adapter")
        require("word1000=3000022" in replay, "missing compute reference")
        require(
            re.search(r"^PASS submissions=23 gpu_ticks=[1-9][0-9]* ", replay, re.MULTILINE),
            "missing GPU counters",
        )
        errors = re.findall(r"wrong=(\d+)", replay)
        require(len(errors) == 23 and not any(map(int, errors)), "unexpected comparison results")
    require(len(set(logs)) == 1, "Windows and WSL differ in their non-timing results")
    if args.artifacts:
        for name, digest in compiled.items():
            for ext, h in [("dxil", digest), ("hlsl", outputs[name]["hlsl_sha256"])]:
                content = (args.artifacts / (name + "." + ext)).read_bytes()
                require(
                    hashlib.sha256(content).hexdigest() == h, "artifact mismatch " + name + "." + ext
                )
    print(
        "PASS: 23 entries, 23 hardware results each on WSL ARM64, Windows ARM64 and x64; all DXC profiles match."
    )


if __name__ == "__main__":
    main()
