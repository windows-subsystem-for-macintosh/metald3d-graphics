#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later

# Builds the GPU path's Linux arm64 parts into build/gpu (sources: scripts/gpu-sources.sh).
# The Linux counterpart of scripts/build-gpu.sh: the same C ABI, no NDK.
#   scripts/build-gpu-linux.sh [lib] [host] [record]     (default: lib host record)
#
#   lib     reims-vgpu's host library for aarch64-unknown-linux-gnu, laid out as
#           build-gpu.sh lays one out: build/gpu/dist/lib/libreims_vgpu.so,
#           bin/reims-vgpu-compile, include/, LICENSES.txt, and bin/harness, the C API's
#           test host. Needs rustup: the working copy names its toolchain (a dated
#           nightly, installed on first use). On this target reims-vgpu-c takes no
#           jemalloc (its Cargo.toml gates it to x86_64 Linux, Android and aarch64
#           macOS), and reims-vgpu-vulkan's build.rs takes the committed metallibs as
#           any other non-macOS host does, so neither the NDK's binutils nor
#           RVG_COMMITTED_METALLIBS is needed here.
#   host    gpu-host (gpu/host) against the library: build/gpu/host/bin, with the
#           library, its helper and LICENSES.txt beside it. Linux links reims_vgpu,
#           dl and pthread only — no mediandk, nativewindow or android — and takes
#           gpu/host/display_headless.hpp in place of display_out.hpp (no --display:
#           the host's present() answers kIOReturnUnsupported and the kernel lets the
#           panel link read the surfaces' pages itself).
#   record  record-device (gpu/record), which writes the record of a device's answers
#           that ikernel --gpu-record reads: build/gpu/host/bin/record-device.
set -eu
. "$(dirname "$0")/../gpu/env.sh"
DIST=$GPU_OUT/dist
T=aarch64-unknown-linux-gnu
# Where cargo puts its artifacts: the working copy's own target directory, or
# CARGO_TARGET_DIR when a build keeps its own (the bookworm builder container does,
# beside the host build's).
TGT=${CARGO_TARGET_DIR:-$RVG/target}
CC_L=${CC:-cc}
# gpu-host.cpp is written against a clang's diagnostics (its (void) casts suppress
# warn_unused_result for clang, not for gcc); the Android build takes the NDK's clang
# too, so the Linux build takes clang++ as well.
CXX_L=${CXX:-clang++}

build_lib() {
    # The metal2vulkan working copy's directory name: reims-vgpu's patch series points
    # Cargo at ../metal2vulkan/crates/…, so a copy under any other name makes Cargo
    # build the pinned git source instead of the patched one (gpu/env.sh says why).
    gpu_check_m2v
    (cd "$RVG" &&
        cargo rustc --release --target $T -p reims-vgpu-c --lib --crate-type cdylib \
            --no-default-features -- -C link-arg=-Wl,-soname,libreims_vgpu.so &&
        cargo build --release --target $T -p reims-vgpu-c -p reims-vgpu-vulkan \
            --no-default-features --bin reims-vgpu-compile)
    rm -rf "$DIST/include/kext"
    mkdir -p "$DIST/lib" "$DIST/bin" "$DIST/include/kext"
    cp "$TGT/$T/release/libreims_vgpu_c.so" "$DIST/lib/libreims_vgpu.so"
    cp "$TGT/$T/release/reims-vgpu-compile" "$DIST/bin/"
    cp "$RVG/crates/reims-vgpu-c/include/reims_vgpu.h" "$DIST/include/"
    cp "$RVG/crates/reims-vgpu-graphics/include"/*.h "$DIST/include/"
    cp "$RVG/guest/kext/src"/*.hpp "$DIST/include/kext/"
    linux_notices "$DIST/LICENSES.txt"
    "$CC_L" -std=c11 -Wall -Wextra -Werror -pedantic -I "$DIST/include" \
        "$RVG/crates/reims-vgpu-c/tests/c/harness.c" -L "$DIST/lib" -lreims_vgpu \
        -Wl,-rpath,'$ORIGIN/../lib' -o "$DIST/bin/harness"
    echo "built $DIST"
}

# The notices build-gpu.sh collects for Android's statically linked jemalloc have no
# subject on aarch64-unknown-linux-gnu, where reims-vgpu-c takes no jemalloc. What the
# parts built here carry: Rust's standard library, statically linked; the C++ runtime
# of gpu-host, statically linked; the C library, linked dynamically. The packaging
# step (a container image) refines this record.
linux_notices() {
    local out=$1
    {
        echo "== reims-vgpu: Rust's standard library (MIT), statically linked"
        echo "== gpu-host: libstdc++ (GPL-3.0-or-later with the GCC runtime library"
        echo "   exception), statically linked"
        echo "== glibc (LGPL-2.1-or-later), linked dynamically"
    } > "$out"
}

build_host() {
    local H=$GPU_OUT/host
    local wire_inc=$DIST/include kext_inc=$DIST/include/kext
    if [ -d "$RVG/crates/reims-vgpu-graphics/include" ]; then
        wire_inc=$RVG/crates/reims-vgpu-graphics/include
    fi
    if [ -d "$RVG/guest/kext/src" ]; then
        kext_inc=$RVG/guest/kext/src
    fi
    if [ ! -s "$DIST/LICENSES.txt" ]; then
        echo "build-gpu-linux.sh: missing $DIST/LICENSES.txt (rebuild with scripts/build-gpu-linux.sh lib)" >&2
        exit 1
    fi
    mkdir -p "$H/bin" "$H/lib"
    cp "$DIST/lib/libreims_vgpu.so" "$H/lib/"
    cp "$DIST/bin/reims-vgpu-compile" "$H/bin/"
    cp "$DIST/LICENSES.txt" "$H/LICENSES.txt"
    "$CXX_L" -std=c++17 -O2 -g -Wall -Wextra -Werror -Wno-unused-parameter \
        -DIDROID_HEADLESS_DISPLAY \
        -I "$wire_inc" -I "$DIST/include" -I "$kext_inc" \
        -I "$REPO/kernel" "$REPO/gpu/host/gpu-host.cpp" -o "$H/bin/gpu-host" \
        -L "$DIST/lib" -lreims_vgpu -ldl -lpthread -static-libstdc++ \
        -Wl,-rpath,'$ORIGIN/../lib:$ORIGIN'
    echo "built $H/bin/gpu-host"
    # The link probe: an independent kHello/kOpen/region check of the host (gpu/tests).
    "$CXX_L" -std=c++17 -O2 -Wall -Wextra -Werror \
        -I "$REPO/kernel" "$REPO/gpu/tests/gpu-link-probe.cpp" -o "$H/bin/gpu-link-probe"
    echo "built $H/bin/gpu-link-probe"
}

build_record() {
    local H=$GPU_OUT/host
    local wire_inc=$DIST/include
    if [ -d "$RVG/crates/reims-vgpu-graphics/include" ]; then
        wire_inc=$RVG/crates/reims-vgpu-graphics/include
    fi
    mkdir -p "$H/bin"
    "$CC_L" -std=c11 -O2 -Wall -Wextra -Werror -I "$wire_inc" -I "$DIST/include" \
        "$REPO/gpu/record/record-device.c" \
        -o "$H/bin/record-device" -L "$DIST/lib" -lreims_vgpu -Wl,-rpath,'$ORIGIN/../lib'
    echo "built $H/bin/record-device"
}

[ $# -gt 0 ] || set -- lib host record
for part in "$@"; do
    case "$part" in
        lib) build_lib ;;
        host) build_host ;;
        record) build_record ;;
        *) echo "build-gpu-linux.sh: no part '$part' (lib, host, record)" >&2; exit 2 ;;
    esac
done