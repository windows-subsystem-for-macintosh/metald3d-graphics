#!/bin/bash
# Relaunch the builder script detached (MateBook WSL)
cd /home/huawei/wsm || exit 1
docker start wsm-gpu-builder >/dev/null 2>&1 && echo "container started" || echo "container start failed"
: > logs/g1-builder.log
setsid nohup bash /mnt/c/Users/HUAWEI/g1-builder.sh > /home/huawei/wsm/logs/g1-builder.log 2>&1 &
echo "BUILDER_PID=$!"
sleep 5
head -4 logs/g1-builder.log 2>&1
echo RELAUNCH_DONE