# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded per-user compiled program cache. No images, shader source or admission decisions."""

import hashlib
import os
import re
import stat
import struct
from pathlib import Path
from secrets import token_hex


class BinaryCache:
    limit = 64 << 20
    max_entries = 4096
    max_file = (2 << 20) + 65536 + 128

    def __init__(self, directory: Path, toolchain: str):
        self.directory = directory
        self.namespace = hashlib.sha256(toolchain.encode()).digest()
        self.enabled = False
        self.files = 0
        self.size = 0
        try:
            if not directory.is_absolute() or directory.resolve() != directory:
                return
            directory.mkdir(mode=0o700, exist_ok=True)
            owner = directory.stat()
            if owner.st_uid != os.getuid() or (owner.st_mode & 0o077):
                return
            for item in directory.iterdir():
                st = item.lstat()
                if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1:
                    return
                self.size += st.st_size
                self.files += 1
                if self.size > self.limit or self.files > self.max_entries:
                    return
            self.enabled = True
        except OSError:
            pass

    def identity(self, key: str, vs: bool):
        if not re.fullmatch("[a-f0-9]{64}", key):
            raise ValueError("bad key")
        tag = hashlib.sha256(self.namespace + bytes([int(vs)]) + bytes.fromhex(key)).digest()
        return tag, self.directory / (tag.hex() + ".mdc")

    @staticmethod
    def valid(binary, plan, vs):
        if not (32 <= len(binary) <= 2 << 20 and binary[:4] == b"DXBC" and 32 <= len(plan) <= 65568):
            return False
        magic, version, vertex, attrs, rows, count, previous, flags = struct.unpack_from("<8I", plan)
        return (
            magic == 0x31444D57
            and version == 1
            and vertex == int(vs)
            and attrs <= 4
            and 1 <= rows <= 128
            and 32 + count * 16 == len(plan)
            and previous == 0
            and flags <= 7
        )

    def get(self, key: str, vs: bool):
        if not self.enabled:
            return None
        tag, f = self.identity(key, vs)
        try:
            fd = os.open(f, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as stream:
                st = os.fstat(stream.fileno())
                if (
                    not stat.S_ISREG(st.st_mode)
                    or st.st_uid != os.getuid()
                    or st.st_nlink != 1
                    or st.st_mode & 0o077
                    or not 100 <= st.st_size <= self.max_file
                ):
                    return None
                data = stream.read(self.max_file + 1)
            if len(data) != st.st_size or data[:32] != hashlib.sha256(tag + data[32:]).digest():
                return None
            (n,) = struct.unpack_from("<I", data, 32)
            binary, plan = data[36 : 36 + n], data[36 + n :]
            return (binary, plan) if self.valid(binary, plan, vs) else None
        except (OSError, ValueError):
            return None

    def put(self, key, vs, binary, plan):
        if not self.enabled or self.files >= self.max_entries or not self.valid(binary, plan, vs):
            return False
        tag, f = self.identity(key, vs)
        body = struct.pack("<I", len(binary)) + binary + plan
        data = hashlib.sha256(tag + body).digest() + body
        if len(data) > self.max_file or self.size + len(data) > self.limit:
            return False
        tmp = f.with_suffix(".new-" + token_hex(6))
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as out:
                out.write(data)
            tmp.replace(f)
            self.files += 1
            self.size += len(data)
            return True
        except OSError:
            return False
