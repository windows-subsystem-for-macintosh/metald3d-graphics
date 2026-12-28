#!/bin/bash
# Install SDL3's X11/Wayland dev libs and restart the G1 build (MateBook WSL)
export DEBIAN_FRONTEND=noninteractive
echo "=== INSTALL X11/WAYLAND DEV LIBS ==="
sudo apt-get install -y -qq --no-install-recommends \
  libx11-dev libxext-dev libxrandr-dev libxcursor-dev libxi-dev libxss-dev libxtst-dev \
  libxkbcommon-dev libdrm-dev libgbm-dev libgl1-mesa-dev libgles-dev libwayland-dev \
  wayland-protocols libudev-dev 2>&1 | tail -3
echo "=== RESTART BUILD WATCHER ==="
cd /home/huawei/wsm || exit 1
: > logs/g1-build.log
nohup bash /mnt/c/Users/HUAWEI/g1-build.sh > /home/huawei/wsm/logs/g1-build.log 2>&1 &
echo "G1_BUILD_PID=$!"
sleep 5
tail -3 logs/g1-build.log 2>&1
echo LAUNCH_G1_BUILD4_DONE