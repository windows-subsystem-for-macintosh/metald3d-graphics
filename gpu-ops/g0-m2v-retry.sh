#!/bin/bash
# Retry metal2vulkan fetch with full history, then apply patches via gpu-sources.sh
cd /home/huawei/wsm/iDroid || exit 1
REV=2d78d33a4aeacb7a25ba39c3d42dea265a008d6a
echo "=== MEM ==="; free -h | head -2
echo "=== M2V RETRY (full fetch) ==="
rm -rf work/src/metal2vulkan
mkdir -p work/src/metal2vulkan
git -C work/src/metal2vulkan init -q
git -C work/src/metal2vulkan remote add origin https://github.com/steelbrain/metal2vulkan
ok=0
for attempt in 1 2 3; do
  echo "--- attempt $attempt ---"
  if git -C work/src/metal2vulkan fetch -q origin "$REV" 2>&1 | tail -3
  then
    if git -C work/src/metal2vulkan cat-file -e "${REV}^{commit}" 2>/dev/null
    then
      git -C work/src/metal2vulkan checkout -q FETCH_HEAD 2>&1 | head -2
      ok=1
      echo "FETCH_OK attempt=$attempt HEAD=$(git -C work/src/metal2vulkan rev-parse HEAD)"
      break
    fi
  fi
  echo "fetch attempt $attempt did not yield the commit"
  sleep 15
done
echo "M2V_FETCH_OK=$ok"
if [ "$ok" = 1 ]; then
  echo "=== GPU SOURCES metal2vulkan (apply patches) ==="
  scripts/gpu-sources.sh metal2vulkan 2>&1 | tail -6
  echo "HEAD=$(git -C work/src/metal2vulkan rev-parse HEAD 2>&1 | head -1)"
  echo "branch=$(git -C work/src/metal2vulkan branch --show-current 2>&1)"
  git -C work/src/metal2vulkan --no-pager log --oneline -2 2>&1
fi
echo "=== M2V_RETRY_DONE ==="