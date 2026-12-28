#!/bin/bash
# G3 v2: recreate wsm-mac-g3 (launchd model) on the persisted image; watch the
# boot and the panel status (the frames=0 / 0x0 question). MateBook WSL.
set -u
LOG=/home/huawei/wsm/logs/g3-v2.log
exec > "$LOG" 2>&1
echo "=== G3-V2 START $(date) ==="
docker rm -f wsm-mac-g3 >/dev/null 2>&1
docker run -d --name wsm-mac-g3 --platform linux/arm64 \
  --security-opt seccomp=unconfined \
  -e WSM_PROFILE=macos -e WSM_GPU=lavapipe -e IDROID_REFRESH=15 -e WSM_PANEL=1280x800@128 \
  -v wsm-macos-data-g3:/data -p 127.0.0.1:8081:8080 \
  wsm-idroid:gpu-dev
echo "launched; waiting 30s"
sleep 30
docker ps --format '{{.Names}} {{.Status}}' | grep g3
echo "--- early logs ---"
docker logs wsm-mac-g3 2>&1 | tail -15
echo "=== STATUS POLL (every 10s, 24 rounds) ==="
for i in $(seq 1 24); do
  sleep 10
  ST=$(curl -s -m 5 http://127.0.0.1:8081/api/status 2>/dev/null || echo "curl-fail")
  echo "t+$(( i * 10 + 30 ))s: $ST"
done
echo "=== GUEST PROCESSES (docker top) ==="
docker top wsm-mac-g3 2>/dev/null | awk '{print $1, $2, $8}' | sort | uniq -c | sort -rn | head -25
echo "=== g2out logs ==="
docker exec wsm-mac-g3 sh -c 'ls -la /data/root/g2out/ 2>/dev/null; for f in /data/root/g2out/*.log; do [ -f "$f" ] && { echo "--- $f"; tail -5 "$f"; }; done' 2>&1 | head -40
echo "=== G3-V2 DONE $(date) ==="
