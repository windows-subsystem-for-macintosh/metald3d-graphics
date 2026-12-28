#!/bin/bash
# Launch the G3 volume copy (MateBook WSL)
cd /home/huawei/wsm || exit 1
mkdir -p logs
: > logs/g3-vol-copy.log
nohup bash /mnt/c/Users/HUAWEI/vol-copy.sh > /home/huawei/wsm/logs/g3-vol-copy.log 2>&1 &
echo "VOLCOPY_PID=$!"
sleep 4
head -4 logs/g3-vol-copy.log 2>&1
echo LAUNCH_VOLCOPY_DONE