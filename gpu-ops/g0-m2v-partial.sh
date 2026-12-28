#!/bin/bash
# Partial-clone fallback for metal2vulkan, then apply patches (MateBook WSL)
cd /home/huawei/wsm/iDroid || exit 1
REV=2d78d33a4aeacb7a25ba39c3d42dea265a008d6a
echo "=== KILL FULL FETCH ==="
pkill -f g0-m2v-retry.sh 2>/dev/null
pkill -f "git -C work/src/metal2vulkan fetch" 2>/dev/null
pkill -f "git-remote-https origin https://github.com/steelbrain/metal2vulkan" 2>/dev/null
pkill -f index-pack 2>/dev/null
sleep 2
rm -rf work/src/metal2vulkan
echo "=== STAGE A: init + shallow blobless fetch ==="
mkdir -p work/src/metal2vulkan
git -C work/src/metal2vulkan init -q
git -C work/src/metal2vulkan remote add origin https://github.com/steelbrain/metal2vulkan
timeout 600 git -C work/src/metal2vulkan fetch --depth 1 --filter=blob:none origin "$REV" 2>&1 | tail -3
if git -C work/src/metal2vulkan rev-parse -q --verify "${REV}^{commit}" >/dev/null 2>&1; then
  echo "STAGE_A_OK"
  git -C work/src/metal2vulkan checkout -q FETCH_HEAD 2>&1 | tail -2
else
  echo "STAGE_A_FAILED, STAGE B: blobless clone"
  rm -rf work/src/metal2vulkan
  timeout 900 git clone --filter=blob:none --no-checkout https://github.com/steelbrain/metal2vulkan work/src/metal2vulkan 2>&1 | tail -3
  git -C work/src/metal2vulkan checkout -q "$REV" 2>&1 | tail -2
fi
echo "HEAD=$(git -C work/src/metal2vulkan rev-parse HEAD 2>&1 | head -1)"
du -sh work/src/metal2vulkan/.git 2>/dev/null
echo "=== APPLY PATCHES VIA gpu-sources.sh ==="
cd /home/huawei/wsm/iDroid
scripts/gpu-sources.sh metal2vulkan 2>&1 | tail -6
echo "HEAD=$(git -C work/src/metal2vulkan rev-parse HEAD 2>&1 | head -1)"
echo "branch=$(git -C work/src/metal2vulkan branch --show-current 2>&1)"
git -C work/src/metal2vulkan --no-pager log --oneline -2 2>&1
echo "M2V_RETRY_DONE (partial-clone path)" >> /home/huawei/wsm/logs/g0-m2v-retry.log
echo "=== M2V_PARTIAL_DONE ==="