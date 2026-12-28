#!/bin/bash
# Wait for the m2v fetch to land (fixed check), then report (MateBook WSL)
M2V=/home/huawei/wsm/iDroid/work/src/metal2vulkan
for i in $(seq 1 12); do
  R=$(git -C "$M2V" rev-parse -q --verify HEAD 2>/dev/null) && [ -n "$R" ] && break
  echo "wait $i: git=$(du -sh "$M2V/.git" 2>/dev/null | cut -f1) procs=$(pgrep -c index-pack 2>/dev/null || echo 0)"
  sleep 25
done
echo "HEAD=$R"
echo "=== RETRY LOG TAIL ==="
tail -12 /home/huawei/wsm/logs/g0-m2v-retry.log 2>/dev/null
echo "=== WAIT2_DONE ==="