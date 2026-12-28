#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -eo pipefail
cd ~/wsm-g4
source venv/bin/activate
cat > arm.ini <<EOF
[binaries]
c = 'aarch64-linux-gnu-gcc'
cpp = 'aarch64-linux-gnu-g++'
ar = 'aarch64-linux-gnu-ar'
strip = 'aarch64-linux-gnu-strip'
pkg-config = 'pkg-config'
[host_machine]
system='linux'
cpu_family='aarch64'
cpu='aarch64'
endian='little'
[properties]
sys_root = '$PWD/sys'
pkg_config_libdir = '$PWD/sys/usr/lib/aarch64-linux-gnu/pkgconfig'
needs_exe_wrapper = true
[built-in options]
c_args = ['-I$PWD/sys/usr/include/aarch64-linux-gnu']
cpp_args = ['-I$PWD/sys/usr/include/aarch64-linux-gnu']
c_link_args = ['-L$PWD/sys/usr/lib/aarch64-linux-gnu']
cpp_link_args = ['-L$PWD/sys/usr/lib/aarch64-linux-gnu']
EOF
meson setup --cross-file arm.ini --buildtype=release --wrap-mode=nodownload -Dgallium-drivers= -Dvulkan-drivers=microsoft-experimental -Dplatforms= -Dglx=disabled -Dopengl=false -Degl=disabled -Dgles1=disabled -Dgles2=disabled -Dgbm=disabled -Dllvm=disabled -Dvideo-codecs= -Dxmlconfig=enabled -Dbuild-tests=false -Dvalgrind=disabled -Dlibunwind=disabled -Doptimization=2 build src/mesa-26.3.3 > meson.log 2>&1 || { tail -31 meson.log;exit 1; }
ninja -C build -j32 src/microsoft/vulkan/libvulkan_dzn.so > ninja.log 2>&1 || { grep -B2 -A5 -E 'FAILED:|error:|[Ee]rror|not found' ninja.log | head -48;exit 1; }
tail -4 ninja.log
aarch64-linux-gnu-strip -o libvulkan_dzn.so build/src/microsoft/vulkan/libvulkan_dzn.so
sha256sum libvulkan_dzn.so
