#!/bin/bash
# Run the compute probe only (MateBook WSL)
cd /tmp || exit 1
SRC=/mnt/c/Users/HUAWEI
glslangValidator -V "$SRC/compute.add.comp" -o compute.add.spv || exit 1
gcc -std=c11 -O2 -Wall -Wextra -o compute_probe "$SRC/compute_probe.c" -lvulkan || exit 1
./compute_probe compute.add.spv
echo "PROBE_EXIT=$?"
echo "=== LVP LIB IDENTITY ==="
ls -la /usr/lib/aarch64-linux-gnu/libvulkan_lvp.so 2>&1
strings /usr/lib/aarch64-linux-gnu/libvulkan_lvp.so 2>/dev/null | grep -im2 'lavapipe\|llvmpipe' || echo "(no name strings found)"
echo "RUN_PROBE_DONE"