#!/bin/bash
# G3 v6: what is loginwindow's stat loop statting, and what does WindowServer
# open? The g3-v4/v5 enter logs show loginwindow (tid 270) cycling stat64 at
# ~9 Hz with no display activity; the path names live behind guest pointers.
# One knob changed: IDROID_ARGS="--log frames,path --only
# WindowServer,loginwindow" (kPath logs every guest path resolution and every
# open). Everything else identical to g3-v5 (v13 image, launchd, Lavapipe,
# WSM_SURFACE_RAM=0, 1280x800@128, 15 Hz, port 8081, full oslog job).
set -u
LOG=/home/huawei/wsm/logs/g3-v6.log
FULL=/home/huawei/wsm/logs/g3-v6-container.log
IMG=wsm-idroid:gpu-dev
VOL=wsm-macos-data-g3
NAME=wsm-mac-g3
exec > "$LOG" 2>&1
echo "=== G3-V6 CONTROLLED LAUNCH $(date '+%F %T %Z') ==="
echo "image: $(docker images --no-trunc --format '{{.ID}}' "$IMG" | head -1)"
docker rm -f "$NAME" >/dev/null 2>&1
docker run -d --name "$NAME" --platform linux/arm64 \
  --security-opt seccomp=unconfined \
  -e WSM_PROFILE=macos -e WSM_GPU=lavapipe -e WSM_SURFACE_RAM=0 \
  -e IDROID_REFRESH=15 -e WSM_PANEL=1280x800@128 \
  -e IDROID_ARGS="--log frames,path --only WindowServer,loginwindow" \
  -v "$VOL":/data -p 127.0.0.1:8081:8080 \
  "$IMG" >/dev/null
CID=$(docker inspect -f '{{.Id}}' "$NAME")
echo "launched $(date '+%F %T %Z') container=${CID:0:12}"
FIRST_FRAME=""
round() {
  local i=$1 T ST RC
  T=$(date '+%T')
  ST=$(curl -s -m 5 http://127.0.0.1:8081/api/status 2>/dev/null || echo "curl-fail")
  RC=$(docker inspect -f 'restarts={{.RestartCount}} status={{.State.Status}}' "$NAME" 2>/dev/null)
  echo "t+$(( i * 10 + 30 ))s wall=$T status=$ST $RC"
  if [ -z "$FIRST_FRAME" ] && printf '%s' "$ST" | grep -q '"frames": *[1-9]'; then
    FIRST_FRAME="$T"
    echo ">>> FIRST FRAME wall=$T status=$ST"
  fi
}
for i in $(seq 1 24); do sleep 10; round "$i"; done
echo "=== FULL LOG CAPTURE ==="
docker logs "$NAME" > "$FULL" 2>&1
echo "container log lines: $(wc -l < "$FULL")"
echo "=== TOP PATHS (the polling targets) ==="
grep "^path " "$FULL" | awk "{print \$2}" | sort | uniq -c | sort -rn | head -25
echo "=== TOP OPENS ==="
grep "^open " "$FULL" | awk "{print \$2}" | sort | uniq -c | sort -rn | head -20
echo "=== FRAME-SWAP MARKERS ==="
grep -E "framebuffer|frame phase|frame info|first swap|home-cores" "$FULL" | grep -v "framebuffers-most" | head -10 || echo "(no kFrames lines)"
echo "=== OSLOG (full capture from the job) ==="
docker cp "$NAME":/data/root/g2out/oslog-full.txt /home/huawei/wsm/logs/g3-v6-oslog-full.txt 2>/dev/null && wc -l /home/huawei/wsm/logs/g3-v6-oslog-full.txt
echo "=== STATUS NOW ==="
curl -s -m 5 http://127.0.0.1:8081/api/status; echo
echo "=== G3-V6 DONE $(date '+%F %T %Z') ==="
