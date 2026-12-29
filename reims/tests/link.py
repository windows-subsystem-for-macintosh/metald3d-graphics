# SPDX-License-Identifier: GPL-3.0-or-later
import subprocess as sp
from pathlib import Path

libs = {
    "/usr/lib/libSystem.B.dylib": "_puts, _fflush, dyld_stub_binder",
    "/usr/lib/libobjc.A.dylib": "_objc_autoreleasePoolPush, _objc_autoreleasePoolPop, _sel_registerName, _objc_msgSend",
    "/System/Library/Frameworks/Metal.framework/Versions/A/Metal": "_MTLCreateSystemDefaultDevice",
}
# Text linker declarations only. The guest loads every implementation from its pinned cache.
files = []
for i, (path, names) in enumerate(libs.items()):
    p = Path(f"imports{i}.tbd")
    p.write_text(f"""--- !tapi-tbd
tbd-version: 4
targets: [ x86_64-macos ]
install-name: '{path}'
exports:
  - targets: [ x86_64-macos ]
    symbols: [ {names} ]
...
""")
    files.append(str(p))
sp.run(
    [
        "clang-18",
        "-target",
        "x86_64-apple-macosx14",
        "-O2",
        "-ffreestanding",
        "-fno-stack-protector",
        "-c",
        "metal.c",
    ],
    check=True,
)
sp.run(
    [
        "ld64.lld-18",
        "-arch",
        "x86_64",
        "-platform_version",
        "macos",
        "14.0",
        "14.0",
        "-o",
        "wsm-metal",
        "metal.o",
        *files,
    ],
    check=True,
)
