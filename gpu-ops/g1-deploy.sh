#!/bin/bash
# Deploy G1 files to the iDroid worktree, verify m2v state, commit (MateBook WSL)
cd /home/huawei/wsm/iDroid || exit 1
echo "=== M2V RETRY STATE ==="
tail -8 /home/huawei/wsm/logs/g0-m2v-retry.log 2>/dev/null
M2V_HEAD=$(git -C work/src/metal2vulkan rev-parse HEAD 2>/dev/null)
M2V_BRANCH=$(git -C work/src/metal2vulkan branch --show-current 2>/dev/null)
echo "m2v HEAD=$M2V_HEAD branch=$M2V_BRANCH"
echo "=== PREVIOUS COMMIT FORMAT ==="
git --no-pager log -1 --format=%B 798a0814 | head -8
echo "=== DEPLOY FILES ==="
cp /mnt/c/Users/HUAWEI/display_headless.hpp gpu/host/display_headless.hpp
cp /mnt/c/Users/HUAWEI/gpu-link-probe.cpp gpu/tests/gpu-link-probe.cpp
cp /mnt/c/Users/HUAWEI/build-gpu-linux.sh scripts/build-gpu-linux.sh
cp /mnt/c/Users/HUAWEI/gpu-host.cpp gpu/host/gpu-host.cpp
chmod +x scripts/build-gpu-linux.sh
ls -la gpu/host/display_headless.hpp gpu/tests/gpu-link-probe.cpp scripts/build-gpu-linux.sh gpu/host/gpu-host.cpp
echo "=== GIT STATUS ==="
git status --porcelain
echo "=== DIFF STAT ==="
git --no-pager diff --stat | tail -4
echo "=== COMMIT ==="
git add gpu/host/display_headless.hpp gpu/host/gpu-host.cpp gpu/tests/gpu-link-probe.cpp scripts/build-gpu-linux.sh
git -c user.name="WSM agent" -c user.email="wsm@local" commit -s -m "wsm: Linux ARM64 GPU host — headless display, link probe, build-gpu-linux.sh

- gpu/host/display_headless.hpp: the headless DisplayOut for a Linux host with no
  display receiver; gpu-host.cpp takes it in place of display_out.hpp on Linux
  (IDROID_HEADLESS_DISPLAY, or __linux__ without __ANDROID__).
- gpu/tests/gpu-link-probe.cpp: an independent kHello/kOpen/region check of the
  host's socket, validating the device record as ikernel's adopt() does.
- scripts/build-gpu-linux.sh: builds reims-vgpu-c's cdylib, reims-vgpu-compile,
  gpu-host and the probe for aarch64-unknown-linux-gnu without the NDK; the host
  links reims_vgpu, dl and pthread only." 2>&1 | tail -3
git --no-pager log --oneline -2
echo "=== G1_DEPLOY_DONE ==="