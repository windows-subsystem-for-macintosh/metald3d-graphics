#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Native WSL ARM64, or pass e.g. --cross-file /path/to/arm.ini to Meson.
# Use a disposable copy of Mesa; never modify the distribution ICD.
set -eu
if [ "$#" -lt 2 ]; then
    echo "usage: tools/build-bridge.sh MESA-25.2.8-SCRATCH BUILD [meson options]" >&2
    exit 2
fi
here=$(cd "$(dirname "$0")" && pwd -P)
src=$(cd "$1" && pwd -P)
out=$2
shift 2
python3 "$here/mesa_overlay.py" "$src"
if [ ! -f "$out/build.ninja" ]; then
    meson setup --buildtype=release --wrap-mode=nodownload -Dgallium-drivers=llvmpipe \
      -Dvulkan-drivers=swrast -Dplatforms= -Dglx=disabled -Dopengl=false -Degl=disabled \
      -Dgles1=disabled -Dgles2=disabled -Dgbm=disabled -Dllvm=enabled -Dshared-llvm=enabled \
      -Dvideo-codecs= -Dxmlconfig=enabled -Dbuild-tests=false -Dvalgrind=disabled \
      -Dlibunwind=disabled -Doptimization=2 -Db_ndebug=true "$@" "$out" "$src"
fi
name=src/gallium/targets/lavapipe/libvulkan_lvp.so
ninja -C "$out" -j "${JOBS:-4}" "$name"
"${STRIP:-strip}" -o "$out/lvp-md.so" "$out/$name"
sha256sum "$out/lvp-md.so"
