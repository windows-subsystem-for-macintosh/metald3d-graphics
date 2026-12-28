# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded reader for the MTLB v2 test-library layout. Hashes cover padded AIR wrappers."""

import re
import subprocess
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from struct import unpack_from


class Refusal(ValueError):
    """Input lies outside the supported subset; do not silently produce a shader."""


def require(test, message):
    if not test:
        raise Refusal(message)


def part(buf, offset, size):
    require(0 <= offset <= len(buf) and 0 <= size <= len(buf) - offset, "truncated range")
    return buf[offset : offset + size]


def number(data, width):
    require(len(data) == width, "unexpected integer width")
    return int.from_bytes(data, "little")


@dataclass(frozen=True)
class Entry:
    name: str
    stage: str
    digest: str
    bitcode: bytes

    def llvm(self, tool="llvm-dis-18"):
        # This proof of concept accepts trusted, locally compiled test inputs only.
        result = subprocess.run(
            [tool, "-o", "-", "-"], input=self.bitcode, capture_output=True, timeout=15, check=False
        )
        require(
            result.returncode == 0, "llvm-dis failed: " + result.stderr.decode(errors="replace")[:200]
        )
        require(len(result.stdout) <= 8 << 20, "IR size limit")
        return result.stdout.decode("utf-8")


class Library:
    @classmethod
    def read(cls, path):
        file = Path(path)
        require(file.stat().st_size <= 64 << 20, "library size limit")
        return cls(file.read_bytes())

    def __init__(self, data):
        require(88 <= len(data) <= 64 << 20, "invalid library length")
        require(data[:4] == b"MTLB" and data[6:8] == b"\x02\x00", "expected MTLB v2")
        self.digest = sha256(data).hexdigest()
        size, table, length, _, _, _, _, base, bytes_ = unpack_from("<9Q", data, 16)
        require(size == len(data) and table >= 88, "invalid library header")
        code = part(data, base, bytes_)
        count = number(part(data, table, 4), 4)
        require(0 < count <= 4096, "invalid function count")
        records = part(data, table + 4, length)
        require(table + 4 + length <= base, "overlapping library sections")
        pos = 0
        self.entries = {}
        for _ in range(count):
            n = number(part(records, pos, 4), 4)
            require(8 <= n <= 65536, "invalid record size")
            record = part(records, pos + 4, n - 4)
            pos += n
            require(record[-4:] == b"ENDT", "missing record terminator")
            tags = self._tags(record[:-4])
            raw = tags[b"NAME"]
            require(
                re.fullmatch(rb"[A-Za-z_][0-9A-Za-z_]{0,126}\x00", raw), "unsupported function name"
            )
            name = raw[:-1].decode("ascii")
            require(name not in self.entries, "duplicate name")
            stage_id = number(tags[b"TYPE"], 1)
            require(stage_id in (0, 1, 2), "unsupported stage")
            stage = ("vertex", "fragment", "kernel")[stage_id]
            require(len(tags[b"OFFT"]) == 24, "bad offsets")
            wrapped = part(code, number(tags[b"OFFT"][16:], 8), number(tags[b"MDSZ"], 8))
            require(
                len(wrapped) >= 20 and sha256(wrapped).digest() == tags[b"HASH"], "AIR hash mismatch"
            )
            magic, version, start, size, _ = unpack_from("<5I", wrapped)
            require(magic == 0x0B17C0DE and not version and start >= 20, "unsupported AIR wrapper")
            bc = part(wrapped, start, size)
            require(bc.startswith(b"BC\xc0\xde"), "LLVM bitstream missing")
            self.entries[name] = Entry(name, stage, tags[b"HASH"].hex(), bc)
        require(pos == len(records), "unused function table bytes")

    @staticmethod
    def _tags(buf):
        tags = {}
        pos = 0
        while pos < len(buf):
            key = part(buf, pos, 4)
            n = number(part(buf, pos + 4, 2), 2)
            require(key not in tags, "duplicate field")
            tags[key] = part(buf, pos + 6, n)
            pos += 6 + n
        require({b"NAME", b"TYPE", b"HASH", b"OFFT", b"MDSZ"} <= tags.keys(), "missing field")
        return tags
