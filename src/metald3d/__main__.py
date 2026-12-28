# SPDX-License-Identifier: GPL-3.0-or-later
import argparse
import hashlib
import json
import sys
from pathlib import Path

from . import Library, Refusal, translate


def main():
    ap = argparse.ArgumentParser(description="Metal AIR to HLSL (test subset, trusted fixtures only)")
    ap.add_argument("library", type=Path)
    ap.add_argument("--output", type=Path, default=Path("build/shaders"))
    ap.add_argument("--llvm-dis", default="llvm-dis-18")
    ap.add_argument("--entry", action="append", help="require a particular function; may repeat")
    args = ap.parse_args()
    lib = Library.read(args.library)
    args.output.mkdir(exist_ok=True, parents=True)
    report = {"library_sha256": lib.digest, "translated": [], "refused": []}
    for name in args.entry or lib.entries:
        if name not in lib.entries:
            raise Refusal("missing entry " + name)
        e = lib.entries[name]
        out = args.output / (name + ".hlsl")
        try:
            text, desc = translate(e.llvm(args.llvm_dis), name, e.stage)
        except Refusal as error:
            report["refused"].append({"name": name, "reason": str(error)})
            print("REFUSE", name, error, file=sys.stderr)
            continue
        desc.update(air_sha256=e.digest, hlsl_sha256=hashlib.sha256(text.encode()).hexdigest())
        out.write_bytes(text.encode())
        report["translated"].append(desc)
        print("OK", name, desc["profile"])
    (args.output / "manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    print("translated", len(report["translated"]), "refused", len(report["refused"]))
    return int(not report["translated"] or bool(args.entry and report["refused"]))


if __name__ == "__main__":
    sys.exit(main())
