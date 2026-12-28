#!/bin/bash
# Install reims-vgpu's full apt_pkgs list, clean sdl3-sys, restart the build (MateBook WSL)
export DEBIAN_FRONTEND=noninteractive
echo "=== INSTALL FULL DEP LIST ==="
sudo apt-get install -y -qq --no-install-recommends \
  pkg-config python3-venv flex bison bzip2 binutils clang \
  libglib2.0-dev libpixman-1-dev libslirp-dev zlib1g-dev libfdt-dev \
  libpipewire-0.3-dev libpulse-dev libasound2-dev libusb-1.0-0-dev \
  libspice-server-dev libgnutls28-dev libzstd-dev \
  libxfixes-dev libwayland-bin libdecor-0-dev \
  libegl-dev libgl-dev libdbus-1-dev libgtk-3-dev 2>&1 | tail -3
echo "=== CLEAN sdl3-sys ==="
cd /home/huawei/wsm/iDroid/work/src/reims-vgpu || exit 1
. "$HOME/.cargo/env" 2>/dev/null
cargo clean --profile release --target aarch64-unknown-linux-gnu -p sdl3-sys 2>&1 | tail -2
echo "=== RESTART BUILD WATCHER ==="
cd /home/huawei/wsm
: > logs/g1-build.log
nohup bash /mnt/c/Users/HUAWEI/g1-build.sh > /home/huawei/wsm/logs/g1-build.log 2>&1 &
echo "G1_BUILD_PID=$!"
sleep 5
tail -3 logs/g1-build.log 2>&1
echo LAUNCH_G1_BUILD5_DONE