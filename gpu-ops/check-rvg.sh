#!/bin/bash
# Quick check: rvg_android symbols + m2v job progress (MateBook WSL)
RVG=/home/huawei/wsm/iDroid/work/src/reims-vgpu
echo "=== RVG_ANDROID_SYMBOLS_IN_HEADER ==="
grep -n "rvg_android" "$RVG/crates/reims-vgpu-c/include/reims_vgpu.h" 2>&1 | head -6
echo "=== HEADER_INCLUDES ==="
head -30 "$RVG/crates/reims-vgpu-c/include/reims_vgpu.h" 2>&1 | grep -n include
echo "=== M2V LOG ==="
tail -14 /home/huawei/wsm/logs/g0-fix-m2v.log 2>/dev/null
echo "=== FIXDONE_COUNT ==="
grep -c "G0_FIX_M2V_DONE" /home/huawei/wsm/logs/g0-fix-m2v.log 2>/dev/null
echo "=== M2V_WORKTREE ==="
git -C /home/huawei/wsm/iDroid/work/src/metal2vulkan rev-parse HEAD 2>&1 | head -1
git -C /home/huawei/wsm/iDroid/work/src/metal2vulkan branch --show-current 2>&1
echo "=== CHECK_DONE ==="