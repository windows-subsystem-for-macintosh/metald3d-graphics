#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Export just the test library from the local G2 metaltri author-built Mach-O."""

import argparse
import hashlib
import struct
from pathlib import Path


def extract(b):
    if not 32 <= len(b) <= 32 << 20 or struct.unpack_from("<I", b)[0] != 0xFEEDFACF:
        raise ValueError("expected thin 64-bit Mach-O test program")
    off = 32
    count, total = struct.unpack_from("<II", b, 16)
    if count > 4096 or total > len(b) - 32:
        raise ValueError("bad commands")
    for i in range(count):
        typ, n = struct.unpack_from("<II", b, off)
        if n < 8 or off + n > 32 + total:
            raise ValueError("invalid command length")
        if typ == 25:
            if n < 72:
                raise ValueError("short segment")
            cnt = struct.unpack_from("<I", b, off + 64)[0]
            if cnt > (n - 72) // 80:
                raise ValueError("bad section table")
            for k in range(cnt):
                sec, segment, _, size, pos = struct.unpack_from("<16s16sQQI", b, off + 72 + 80 * k)
                if sec.rstrip(b"\0") == b"__metallib" and segment.rstrip(b"\0") == b"__DATA":
                    lib = b[pos : pos + size]
                    if (
                        len(lib) != size
                        or lib[:4] != b"MTLB"
                        or b"triple_plus_one" not in lib
                        or b"tri_vertex_own" not in lib
                    ):
                        raise ValueError("not G2 metaltri")
                    return lib
        off += n
    raise ValueError("missing __DATA,__metallib")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("binary", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    data = extract(args.binary.read_bytes())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(data)
    print(len(data), hashlib.sha256(data).hexdigest())
