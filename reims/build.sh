#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Standalone Reims wire v3 workspace. No Vulkan or Mesa runtime or build targets.
set -euo pipefail
cd "$(dirname "$0")"
case "${1:-}" in
    ""|--test) ;;
    *) echo "usage: bash reims/build.sh [--test]" >&2; exit 2 ;;
esac
out=$PWD/build
pkg=crates/reims-vgpu-d3d12
gpu=${WSM_GPU_HOST:-${WSM_TAHOE_ROOT:-}/gpu-host-x64}
archive=${REIMS_ARCHIVE:-$gpu/reims-vgpu.tar.gz}
rev=3b899cbdf39314775630789ea9969b660c89e82a
sha=3cd3f7da4087ade4af1033cf236ceb96aeec79da70942efa9860761e10a8b5d5
if [[ ! -r "$archive" ]]; then
    echo "Set REIMS_ARCHIVE or WSM_TAHOE_ROOT; see reims/README.md" >&2
    exit 2
fi
printf '%s  %s\n' "$sha" "$archive" | sha256sum -c -
mkdir -p "$out"
# Only extract the transport crate. Never patch the installed Reims checkout.
tar -xzf "$archive" --strip-components=1 -C "$out" "reims-vgpu-$rev/crates/reims-vgpu-graphics"
patch -s --batch --fuzz=0 -d "$out" -p1 < wire-v3.patch
export PATH="$HOME/.cargo/bin:$PATH" CARGO_TARGET_DIR="$out/cargo"
if [[ -z ${CARGO_HOME:-} && -f "$gpu/cargo/config.toml" ]]; then
    export CARGO_HOME="$gpu/cargo" CARGO_NET_OFFLINE=true
fi
cargo test --locked --release -p reims-vgpu-d3d12
if [[ ${1:-} == --test ]]; then exit 0; fi

wsl=/usr/lib/wsl/lib
if [[ ! -c /dev/dxg || ! -f "$gpu/gpu-host.base.cpp" ]]; then
    echo "Need WSL GPU-PV and the prepared headless gpu-host sources; see reims/README.md" >&2
    exit 2
fi
DX_INCLUDE=${DX_INCLUDE:-/usr/include}
if [[ -n ${DX_HEADERS_DEB:-} ]]; then
    dpkg-deb -x "$DX_HEADERS_DEB" "$out/headers"
    DX_INCLUDE="$out/headers/usr/include"
fi
cmp "$gpu/include/reims_graphics_wire.h" "$out/crates/reims-vgpu-graphics/include/reims_graphics_wire.h"
cargo build --locked --release -p reims-vgpu-d3d12
cxx=(clang++ -std=c++17 -fPIC -O2 -Wall -Wextra -Werror -Wno-unused-parameter
    -I"$gpu/include" -I../runtime -isystem "$DX_INCLUDE" -isystem "$DX_INCLUDE/wsl/stubs")
"${cxx[@]}" -shared "$pkg/native.cpp" "$out/cargo/release/libreims_vgpu_d3d12.a" \
    -L"$wsl" -Wl,-rpath,"$wsl" -Wl,-soname,libreims_vgpu.so -Wl,-z,defs \
    -ld3d12 -ldxcore -ldl -lpthread -o "$out/libreims_vgpu.so"
# Use the headless host, not the local Compose / display adapter.
"${cxx[@]}" -DIDROID_HEADLESS_DISPLAY -I"$gpu/include/kext" -I../gpu-ops/g1 \
    -I"$gpu/src/host" "$gpu/gpu-host.base.cpp" -L"$out" -lreims_vgpu -ldl -lpthread \
    '-Wl,-rpath,$ORIGIN' -o "$out/gpu-host"
ldd "$out/gpu-host" | tee "$out/dependencies.txt"
if grep -Eiq 'not found|vulkan|mesa|gallium|llvmpipe|libLLVM' "$out/dependencies.txt"; then exit 1; fi
cargo tree --locked -p reims-vgpu-d3d12 > "$out/dependencies-rust.txt"
mkdir -p "$out/probe"
cp tests/{link.py,metal.c} "$out/probe/"
(cd "$out/probe" && python3 -B link.py)
