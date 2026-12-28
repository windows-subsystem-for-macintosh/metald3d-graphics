#!/bin/bash
# Restart the G1 build watcher (MateBook WSL)
cd /home/huawei/wsm || exit 1
: > logs/g1-build.log
nohup bash /mnt/c/Users/HUAWEI/g1-build.sh > /home/huawei/wsm/logs/g1-build.log 2>&1 &
echo "G1_BUILD_PID=$!"
sleep 3
head -3 logs/g1-build.log 2>&1
echo LAUNCH_G1_BUILD2_DONE