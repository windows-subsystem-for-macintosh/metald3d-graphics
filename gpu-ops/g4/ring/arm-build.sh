#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -e
h=../debs/headers/usr
g++ -std=c++17 -O3 -I$h/include -I$h/include/wsl/stubs "$@" -L$h/lib/aarch64-linux-gnu -lDirectX-Guids -L/usr/lib/wsl/lib -ld3d12 -ldxcore -Wl,-rpath,/usr/lib/wsl/lib
