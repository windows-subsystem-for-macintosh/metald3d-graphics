#!/bin/bash
# G1: bookworm builder container — rebuild the GPU parts against glibc 2.36 and
# verify them bookworm-native (harness + handshake). Runs in MateBook WSL.
set -u
REPO=/home/huawei/wsm/iDroid
echo "=== BUILDER CONTAINER ==="
if docker ps -a --format '{{.Names}}' | grep -qx wsm-gpu-builder; then
  docker start wsm-gpu-builder >/dev/null 2>&1 || true
else
  docker run -d --name wsm-gpu-builder --security-opt seccomp=unconfined \
    -v "$REPO":/work -w /work debian:bookworm-slim sleep infinity >/dev/null
fi
docker exec wsm-gpu-builder bash -c '
export DEBIAN_FRONTEND=noninteractive
echo "--- apt deps ---"
apt-get update -qq >/dev/null 2>&1
apt-get install -y -qq --no-install-recommends \
  build-essential clang cmake ninja-build pkg-config python3 git curl ca-certificates xz-utils file \
  libvulkan1 libvulkan-dev vulkan-tools mesa-vulkan-drivers \
  libglib2.0-dev libpixman-1-dev libslirp-dev zlib1g-dev libfdt-dev libpipewire-0.3-dev \
  libpulse-dev libasound2-dev libusb-1.0-0-dev libspice-server-dev libgnutls28-dev libzstd-dev \
  libx11-dev libxext-dev libxrandr-dev libxcursor-dev libxi-dev libxfixes-dev libxss-dev \
  libxtst-dev libxkbcommon-dev libwayland-dev libwayland-bin libdecor-0-dev wayland-protocols \
  libegl-dev libgl-dev libdrm-dev libgbm-dev libdbus-1-dev libudev-dev libgtk-3-dev \
  flex bison bzip2 binutils >/dev/null 2>&1
echo "apt-done rc=$?"
echo "--- rustup ---"
curl --proto "=https" --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --default-toolchain none --profile minimal >/dev/null 2>&1
echo "rustup-done rc=$?"
' 2>&1 | tail -6
echo "=== TOOLCHAIN (nightly-2026-11-03 auto-installs from rust-toolchain.toml) ==="
docker exec -w /work/work/src/reims-vgpu wsm-gpu-builder bash -c '. /root/.cargo/env 2>/dev/null; timeout 900 cargo --version 2>&1 | tail -2'
echo "=== BUILD (bookworm, separate target dir) ==="
docker exec -w /work wsm-gpu-builder bash -c '
. /root/.cargo/env 2>/dev/null
export CARGO_TARGET_DIR=/work/build/ctgt-bookworm
scripts/build-gpu-linux.sh lib host record > /tmp/b-build.log 2>&1
echo "BUILD_EXIT=$?"
tail -8 /tmp/b-build.log
' 2>&1
echo "=== HARNESS INSIDE BOOKWORM (Mesa 22.3 lavapipe floor) ==="
docker exec -w /work wsm-gpu-builder bash -c '
export VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/lvp_icd.aarch64.json
ls /usr/share/vulkan/icd.d/ 2>/dev/null | head -6
timeout 300 build/gpu/dist/bin/harness > /tmp/b-harness.log 2>&1
echo "HARNESS_EXIT=$?"
tail -3 /tmp/b-harness.log
' 2>&1
echo "=== HANDSHAKE INSIDE BOOKWORM ==="
docker exec -w /work wsm-gpu-builder bash -c '
export VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/lvp_icd.aarch64.json
rm -f /tmp/gpu-b.sock
build/gpu/host/bin/gpu-host -v --surface-ram 0 /tmp/gpu-b.sock > /tmp/b-host.log 2>&1 &
HPID=$!
sleep 3
timeout 150 build/gpu/host/bin/gpu-link-probe /tmp/gpu-b.sock > /tmp/b-probe.log 2>&1
echo "PROBE_EXIT=$?"
tail -9 /tmp/b-probe.log
kill $HPID 2>/dev/null; wait $HPID 2>/dev/null
tail -4 /tmp/b-host.log
' 2>&1
echo "=== BUILDER_DONE ==="