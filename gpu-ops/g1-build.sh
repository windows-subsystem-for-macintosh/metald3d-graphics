#!/bin/bash
# G1 build watcher with retry (MateBook WSL) — v2: retry loop; launched with setsid
cd /home/huawei/wsm/iDroid || exit 1
echo "=== WAITING FOR M2V RETRY ==="
for i in $(seq 1 40); do
  if grep -q "M2V_RETRY_DONE" /home/huawei/wsm/logs/g0-m2v-retry.log 2>/dev/null; then break; fi
  sleep 30
done
M2V_HEAD=$(git -C work/src/metal2vulkan rev-parse -q --verify HEAD 2>/dev/null)
M2V_BRANCH=$(git -C work/src/metal2vulkan branch --show-current 2>/dev/null)
if [ -z "$M2V_HEAD" ]; then
  echo "FATAL: metal2vulkan incomplete after waiting"
  tail -8 /home/huawei/wsm/logs/g0-m2v-retry.log 2>/dev/null
  exit 1
fi
echo "m2v HEAD=$M2V_HEAD branch=$M2V_BRANCH"
echo "=== CARGO ==="
. "$HOME/.cargo/env" 2>/dev/null
(cd work/src/reims-vgpu && cargo --version 2>&1 | head -1)
echo "=== BUILD (lib host record, retrying) ==="
BUILD_EXIT=1
for attempt in 1 2 3 4 5; do
  scripts/build-gpu-linux.sh lib host record > /tmp/g1-build.log 2>&1
  BUILD_EXIT=$?
  echo "attempt $attempt: BUILD_EXIT=$BUILD_EXIT"
  [ "$BUILD_EXIT" -eq 0 ] && break
  tail -6 /tmp/g1-build.log
  sleep 10
done
echo "BUILD_EXIT=$BUILD_EXIT"
tail -25 /tmp/g1-build.log
ls -la build/gpu/host/bin/ build/gpu/dist/bin/ build/gpu/dist/lib/ 2>&1
echo "=== G1_BUILD_DONE ==="