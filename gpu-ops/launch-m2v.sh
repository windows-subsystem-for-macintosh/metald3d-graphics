#!/bin/bash
# Launch the m2v fix job (MateBook WSL)
cd /home/huawei/wsm || exit 1
mkdir -p logs
: > logs/g0-fix-m2v.log
nohup bash /mnt/c/Users/HUAWEI/g0-fix-m2v.sh > /home/huawei/wsm/logs/g0-fix-m2v.log 2>&1 &
echo "M2V_PID=$!"
sleep 6
echo "--- log head ---"
head -8 logs/g0-fix-m2v.log 2>&1
echo "--- procs ---"
ps -eo pid,etime,args | grep -E "gpu-sources|git-remote|fetch" | grep -v grep | head -3
echo LAUNCH_M2V_DONE