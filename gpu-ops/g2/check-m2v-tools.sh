#!/bin/bash
# Inspect metal2vulkan tooling and committed metallibs (MateBook WSL)
cd /home/huawei/wsm/iDroid/work/src || exit 1
echo "=== METALLIBS DIR (committed) ==="
ls reims-vgpu/crates/reims-vgpu-vulkan/metallibs/ 2>/dev/null | head -12
du -sh reims-vgpu/crates/reims-vgpu-vulkan/metallibs/ 2>/dev/null
echo "=== M2V DEVTOOLS ==="
ls metal2vulkan/crates/metal2vulkan-devtools/src/ 2>/dev/null | head -10
grep -n "\[\[bin\]\]" -A3 metal2vulkan/crates/metal2vulkan-devtools/Cargo.toml 2>/dev/null | head -8
echo "=== M2V HARNESS ==="
ls metal2vulkan/crates/metal2vulkan-harness/src/ 2>/dev/null | head -8
grep -n "\[\[bin\]\]" -A3 metal2vulkan/crates/metal2vulkan-harness/Cargo.toml 2>/dev/null | head -8
echo "=== M2V AIR CRATE ==="
ls metal2vulkan/crates/metal2vulkan-air/src/ 2>/dev/null | head -10
echo "=== SHADER COMPILE REFERENCES ==="
grep -rln "newLibraryWithSource\|compileShader\|msl_to\|metalToSpirv\|mslToSpirv" metal2vulkan/crates/*/src/ 2>/dev/null | head -8
echo "=== INSPECT2_DONE ==="