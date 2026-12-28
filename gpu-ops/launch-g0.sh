#!/bin/bash
# Launch G0 background jobs on MateBook WSL (called once via ssh)
cd /home/huawei/wsm || exit 1
mkdir -p logs
nohup bash /mnt/c/Users/HUAWEI/g0-rust-sources.sh > /home/huawei/wsm/logs/g0-rust-sources.log 2>&1 &
echo "RUST_PID=$!"
nohup bash /mnt/c/Users/HUAWEI/g0-bookworm.sh > /home/huawei/wsm/logs/g0-bookworm.log 2>&1 &
echo "BOOKWORM_PID=$!"
echo "LAUNCHED"