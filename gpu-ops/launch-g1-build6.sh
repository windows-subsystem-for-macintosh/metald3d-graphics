#!/bin/bash
# Launch the G1 build watcher detached (setsid) (MateBook WSL)
cd /home/huawei/wsm || exit 1
: > logs/g1-build.log
setsid nohup bash /mnt/c/Users/HUAWEI/g1-build.sh > /home/huawei/wsm/logs/g1-build.log 2>&1 &
echo "G1_BUILD_PID=$!"
sleep 4
head -3 logs/g1-build.log 2>&1
echo LAUNCH_G1_BUILD6_DONE