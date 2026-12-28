#!/bin/bash
# Install the SDL3 build deps and restart the G1 build (MateBook WSL)
export DEBIAN_FRONTEND=noninteractive
echo "=== INSTALL cmake/make/ninja ==="
sudo apt-get install -y -qq --no-install-recommends cmake make ninja-build 2>&1 | tail -2
cmake --version | head -1
make --version | head -1
echo "=== RESTART BUILD WATCHER ==="
cd /home/huawei/wsm || exit 1
: > logs/g1-build.log
nohup bash /mnt/c/Users/HUAWEI/g1-build.sh > /home/huawei/wsm/logs/g1-build.log 2>&1 &
echo "G1_BUILD_PID=$!"
sleep 5
tail -4 logs/g1-build.log 2>&1
echo LAUNCH_G1_BUILD3_DONE