#!/bin/bash
# Launch the G3 run script (MateBook WSL)
cd /home/huawei/wsm || exit 1
mkdir -p logs
: > logs/g3-run.log
nohup bash /mnt/c/Users/HUAWEI/g3-run.sh > /home/huawei/wsm/logs/g3-run.log 2>&1 &
echo "G3_PID=$!"
sleep 3
head -3 logs/g3-run.log 2>&1
echo LAUNCH_G3_DONE