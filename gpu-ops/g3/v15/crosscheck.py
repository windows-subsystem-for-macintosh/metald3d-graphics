#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross-build the exact launch sources for verification only. Never installed on a device."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

import launch


def check(zig, root):
    with zipfile.ZipFile(io.BytesIO(launch.bundle())) as payload:
        payload.extractall(root)
    src, out = root/'src', root/'obj'
    out.mkdir()
    env = dict(os.environ, ZIG_GLOBAL_CACHE_DIR=str(root/'global'), ZIG_LOCAL_CACHE_DIR=str(root/'local'))
    target = ['-target', 'aarch64-linux-gnu.2.39']
    options = ['c++', '-std=c++20', '-fno-rtti', '-fno-exceptions', '-fno-stack-protector',
               '-U_FORTIFY_SOURCE', '-D_FORTIFY_SOURCE=0', '-Wall', '-Wextra', '-Wno-unused-parameter',
               '-O1', '-DNDEBUG']
    files = [src/f for f in re.findall(r'^  (kernel/\w+\.(?:cpp|S))\s*$',
                                       (src/'CMakeLists.txt').read_text(), re.M)]
    if len(files) != 54:
        raise ValueError("source list has changed, review flags")

    def compile_one(f):
        obj = out/(f.name+'.o')
        args = options.copy() if f.suffix == '.cpp' else ['cc']
        if f.name == 'avc.cpp':
            args.extend(['-ffixed-x18', '-mno-outline-atomics'])
        subprocess.run([zig, *args, *target, '-I'+str(src/'kernel'), '-c', str(f), '-o', str(obj)],
                       env=env, timeout=180, check=True)
        return str(obj)

    with ThreadPoolExecutor(5) as pool:
        objects = list(pool.map(compile_one, files))
    subprocess.run([zig, 'c++', *target, '-O1', '-no-pie', *objects, '-o', str(out/'ikernel')],
                   env=env, timeout=300, check=True)
    data = (out/'ikernel').read_bytes()
    if not data.startswith(b'\x7fELF\x02\x01') or data[18:20] != b'\xb7\x00':
        raise ValueError('unexpected architecture')
    for event in [b'login15 begin', b'login15 end', b'fs15 pid=', b'v15-ipc hook', b'ipc-send seq']:
        if event not in data:
            raise ValueError('missing trace point '+event.decode())
    print(len(objects), "objects. AArch64 ELF linked. Verification only.", hashlib.sha256(data).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zig', help='Zig 0.14.1 executable')
    with tempfile.TemporaryDirectory(prefix='wsm15-check-') as path:
        check(parser.parse_args().zig, Path(path))
