#!/bin/bash
# Relaunch G0 jobs: rust sources + bookworm compute v2 (MateBook WSL)
cd /home/huawei/wsm || exit 1
mkdir -p logs
: > logs/g0-rust-sources.log
: > logs/g0-bookworm2.log
nohup bash /mnt/c/Users/HUAWEI/g0-rust-sources.sh > /home/huawei/wsm/logs/g0-rust-sources.log 2>&1 &
echo "RUST_PID=$!"
nohup bash /mnt/c/Users/HUAWEI/g0-bookworm2.sh > /home/huawei/wsm/logs/g0-bookworm2.log 2>&1 &
echo "BOOKWORM_PID=$!"
sleep 8
echo "=== AFTER 8s ==="
ps -eo pid,etime,args | grep -E "g0-rust|g0-bookworm|rustup|curl" | grep -v grep | head -6
echo "--- rust log head ---"
head -5 logs/g0-rust-sources.log 2>&1
echo "LAUNCHED2"