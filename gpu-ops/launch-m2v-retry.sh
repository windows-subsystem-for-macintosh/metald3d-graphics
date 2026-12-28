#!/bin/bash
# Launch m2v retry + report toolchain state (MateBook WSL)
cd /home/huawei/wsm || exit 1
echo "=== TOOLCHAINS INSTALLED ==="
ls /home/huawei/.rustup/toolchains/ 2>&1
echo "=== FIX-M2V LOG TAIL ==="
tail -8 logs/g0-fix-m2v.log 2>/dev/null
echo "=== LAUNCH RETRY ==="
: > logs/g0-m2v-retry.log
nohup bash /mnt/c/Users/HUAWEI/g0-m2v-retry.sh > /home/huawei/wsm/logs/g0-m2v-retry.log 2>&1 &
echo "RETRY_PID=$!"
echo LAUNCH_RETRY_DONE