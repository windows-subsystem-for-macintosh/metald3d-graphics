#!/bin/bash
# Check the compile helper and committed shader artifacts (MateBook WSL)
cd /home/huawei/wsm/iDroid || exit 1
echo "=== REIMS-VGPU-COMPILE HELP ==="
build/gpu/dist/bin/reims-vgpu-compile --help 2>&1 | head -25 || true
echo "=== COMMITTED DIRS ==="
ls work/src/reims-vgpu/crates/reims-vgpu-vulkan/ 2>/dev/null | head -15
find work/src/reims-vgpu/crates/reims-vgpu-vulkan -maxdepth 2 -type d -name "*ommit*" 2>/dev/null | head -3
echo "=== COMMITTED CONTENTS ==="
C=$(find work/src/reims-vgpu/crates/reims-vgpu-vulkan -maxdepth 2 -type d -name "*ommit*" 2>/dev/null | head -1)
[ -n "$C" ] && ls "$C" | head -15
echo "=== M2V COMPILE TOOLING ==="
ls work/src/metal2vulkan/crates/ 2>/dev/null
grep -rn "fn main" work/src/metal2vulkan/crates/*/src/main.rs 2>/dev/null | head -5
echo "=== CHECK_DONE ==="