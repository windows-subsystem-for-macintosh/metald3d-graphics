#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Execute in runtime/wsm on the WSL ARM64 machine. No driver installation.
set -eu
: "${DX:=/usr}"
g++ -std=c++17 -O3 -Wall -Wextra -Werror -fno-gnu-unique -fPIC -shared \
    -I"$DX/include" -I"$DX/include/wsl/stubs" backend.cpp \
    -L"$DX/lib/aarch64-linux-gnu" -lDirectX-Guids -L/usr/lib/wsl/lib -ld3d12 -ldxcore \
    -Wl,-z,defs,-rpath,/usr/lib/wsl/lib -o libmetald3d.so
sha256sum libmetald3d.so
