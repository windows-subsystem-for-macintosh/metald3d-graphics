#!/bin/bash
# Peek at the m2v metallib tooling and the committed metallibs manifest (MateBook WSL)
head -35 /home/huawei/wsm/iDroid/work/src/metal2vulkan/crates/metal2vulkan-devtools/src/metallib.rs 2>/dev/null
echo "---METALLIBS.TOML---"
head -20 /home/huawei/wsm/iDroid/work/src/reims-vgpu/crates/reims-vgpu-vulkan/metallibs/metallibs.toml 2>/dev/null
echo "---BUILD.RS COMMITTED PATH---"
grep -n -B2 -A6 "COMMITTED\|committed" /home/huawei/wsm/iDroid/work/src/reims-vgpu/crates/reims-vgpu-vulkan/build.rs 2>/dev/null | head -25
echo "---M2V PEAK_DONE---"