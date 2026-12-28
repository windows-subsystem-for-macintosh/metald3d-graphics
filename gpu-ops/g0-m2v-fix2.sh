#!/bin/bash
# Fix metal2vulkan working copy: fetch the tree's blobs, checkout, apply patches
cd /home/huawei/wsm/iDroid || exit 1
REV=2d78d33a4aeacb7a25ba39c3d42dea265a008d6a
echo "=== FETCH TREE BLOBS (depth 1, blob limit 1G) ==="
timeout 600 git -C work/src/metal2vulkan fetch --depth 1 --filter=blob:limit=1073741824 origin "$REV" 2>&1 | tail -3
echo "=== CHECKOUT ==="
git -C work/src/metal2vulkan checkout -q "$REV" 2>&1 | tail -3
echo "HEAD=$(git -C work/src/metal2vulkan rev-parse HEAD 2>&1 | head -1)"
echo "branch=$(git -C work/src/metal2vulkan branch --show-current 2>&1)"
echo "dirty=$(git -C work/src/metal2vulkan status --porcelain 2>&1 | head -3)"
echo "=== APPLY PATCHES VIA gpu-sources.sh ==="
scripts/gpu-sources.sh metal2vulkan 2>&1 | tail -6
echo "HEAD=$(git -C work/src/metal2vulkan rev-parse HEAD 2>&1 | head -1)"
echo "branch=$(git -C work/src/metal2vulkan branch --show-current 2>&1)"
git -C work/src/metal2vulkan --no-pager log --oneline -2 2>&1
echo "=== M2V_FIX2_DONE ==="