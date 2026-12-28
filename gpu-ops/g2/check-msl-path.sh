#!/bin/bash
# Check m2v's MSL source handling and the xtask metallibs generator (MateBook WSL)
cd /home/huawei/wsm/iDroid/work/src || exit 1
echo "=== M2V: SOURCE/LIBRARY HANDLING ==="
grep -rn "newLibraryWithSource\|libraryWithSource\|from_source\|msl_source\|shader_source" metal2vulkan/crates/*/src/ reims-vgpu/crates/*/src/ 2>/dev/null | head -10
echo "=== M2V: MSL PARSER PRESENCE ==="
grep -rln "msl\|MSL" metal2vulkan/crates/metal2vulkan/src/ 2>/dev/null | head -8
ls metal2vulkan/crates/metal2vulkan/src/ 2>/dev/null | head -20
echo "=== XTASK METALLIBS ==="
grep -rn "metallibs" reims-vgpu/xtask/src/*.rs 2>/dev/null | head -6
ls reims-vgpu/xtask/src/ 2>/dev/null | head -15
echo "=== BUILD.RS .metal SOURCES ==="
grep -n "\.metal\b\|METAL_SRCS\|metal_srcs" reims-vgpu/crates/reims-vgpu-vulkan/build.rs 2>/dev/null | head -8
echo "=== CHECK3_DONE ==="