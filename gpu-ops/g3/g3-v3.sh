#!/bin/bash
# G3 v3: the 12-25 review's controlled launch. One change from g3-v2:
# IDROID_ARGS="--log frames" (WSM_SURFACE_RAM=0 stated explicitly; the
# entrypoint default was already 0). Fixed per the review: the v13 image
# (a18566f44fca), the launchd model, Lavapipe, 1280x800@128, 15 Hz, port
# 8081. ~270 s observation window, extended by 120 s while the guest still
# shows render activity. Records wall-clock times, restart counts and status
# transitions; on the first frame, injects a touch click, keeps polling, and
# saves two JPEGs at different times with their frame numbers. The full
# container log is kept untruncated beside the summary. Runs on MateBook WSL.
set -u
LOG=/home/huawei/wsm/logs/g3-v3.log
FULL=/home/huawei/wsm/logs/g3-v3-container.log
IMG=wsm-idroid:gpu-dev
VOL=wsm-macos-data-g3
NAME=wsm-mac-g3
exec > "$LOG" 2>&1
echo "=== G3-V3 CONTROLLED LAUNCH $(date '+%F %T %Z') ==="
echo "image: $(docker images --no-trunc --format '{{.ID}}' "$IMG" | head -1)"
docker images --format '{{.Repository}}:{{.Tag}} {{.ID}}' | grep wsm-idroid | head -4
echo "volume holders before launch: $(docker ps -a --filter volume="$VOL" --format '{{.Names}}' | tr '\n' ' ')"
docker rm -f "$NAME" >/dev/null 2>&1
docker run -d --name "$NAME" --platform linux/arm64 \
  --security-opt seccomp=unconfined \
  -e WSM_PROFILE=macos -e WSM_GPU=lavapipe -e WSM_SURFACE_RAM=0 \
  -e IDROID_REFRESH=15 -e WSM_PANEL=1280x800@128 \
  -e IDROID_ARGS="--log frames" \
  -v "$VOL":/data -p 127.0.0.1:8081:8080 \
  "$IMG" >/dev/null
CID=$(docker inspect -f '{{.Id}}' "$NAME")
echo "launched $(date '+%F %T %Z') container=${CID:0:12} env: WSM_GPU=lavapipe WSM_SURFACE_RAM=0 IDROID_REFRESH=15 WSM_PANEL=1280x800@128 IDROID_ARGS=--log frames"
sleep 30
echo "--- early logs ---"
docker logs "$NAME" 2>&1 | head -15
FIRST_FRAME=""
round() {
  local i=$1 T ST RC
  T=$(date '+%T')
  ST=$(curl -s -m 5 http://127.0.0.1:8081/api/status 2>/dev/null || echo "curl-fail")
  RC=$(docker inspect -f 'restarts={{.RestartCount}} status={{.State.Status}}' "$NAME" 2>/dev/null)
  echo "t+$(( i * 10 + 30 ))s wall=$T status=$ST $RC"
  if [ -z "$FIRST_FRAME" ] && printf '%s' "$ST" | grep -q '"frames": *[1-9]'; then
    FIRST_FRAME="$T"
    echo ">>> FIRST FRAME (first IDFB/JPEG) wall=$T status=$ST"
  fi
}
for i in $(seq 1 24); do sleep 10; round "$i"; done
RECENT=$(docker logs --since 60s "$NAME" 2>&1 | grep -c "reims-vgpu" || true)
if [ -z "$FIRST_FRAME" ] && [ "${RECENT:-0}" -gt 0 ]; then
  echo "--- extending: ${RECENT} reims-vgpu lines in the last 60 s, no frame yet ---"
  docker logs --since 60s "$NAME" 2>&1 | grep "reims-vgpu" | tail -3
  for i in $(seq 25 36); do sleep 10; round "$i"; done
fi
echo "=== FULL LOG CAPTURE ==="
docker logs "$NAME" > "$FULL" 2>&1
echo "container log lines: $(wc -l < "$FULL") -> $FULL"
echo "=== RESTART / HANDSHAKE COUNT ==="
echo "handshake-passed lines: $(grep -c 'handshake passed' "$FULL")"
echo "restartcount: $(docker inspect -f '{{.RestartCount}}' "$NAME")"
echo "=== FRAME-SWAP MARKERS (--log frames) ==="
grep -n -E "framebuffer|frame phase|frame info|first swap|home-cores" "$FULL" | head -30 || echo "(no kFrames lines)"
echo "=== PANEL / DISPLAY MARKERS ==="
grep -n -iE "mac-panel|--panel|scanout|IOMobileFramebuffer|displaypolicyd" "$FULL" | head -20
echo "=== PROCESS TALLY ==="
docker exec "$NAME" sh -c 'for f in /proc/[0-9]*/comm; do cat "$f" 2>/dev/null; done | sort | uniq -c | sort -rn | head -20' 2>&1
echo "=== STATUS NOW ==="
curl -s -m 5 http://127.0.0.1:8081/api/status; echo
if [ -n "$FIRST_FRAME" ]; then
  echo "=== INPUT INJECTION (first frame at $FIRST_FRAME) ==="
  curl -s -m 5 -X POST -H 'Content-Type: application/json' -d '{"phase":0,"x":0.5,"y":0.62}' http://127.0.0.1:8081/api/touch >/dev/null; echo "touch-down sent $(date '+%T')"
  sleep 1
  curl -s -m 5 -X POST -H 'Content-Type: application/json' -d '{"phase":2,"x":0.5,"y":0.62}' http://127.0.0.1:8081/api/touch >/dev/null; echo "touch-up sent $(date '+%T')"
  sleep 15
  echo "status after input: $(curl -s -m 5 http://127.0.0.1:8081/api/status)"
  echo "--- frame/touch markers after input ---"
  docker logs --since 40s "$NAME" 2>&1 | grep -E "framebuffer|frame phase|frame info|touch|pointer|cursor|mouse" | head -15
  echo "=== FRAME EVIDENCE (two moments, frame numbers) ==="
  curl -s -m 10 http://127.0.0.1:8081/frame.jpg -o /home/huawei/wsm/logs/g3-v3-frameA.jpg
  echo "frameA: $(curl -s -m 5 http://127.0.0.1:8081/api/status)"
  sleep 12
  curl -s -m 10 http://127.0.0.1:8081/frame.jpg -o /home/huawei/wsm/logs/g3-v3-frameB.jpg
  echo "frameB: $(curl -s -m 5 http://127.0.0.1:8081/api/status)"
  md5sum /home/huawei/wsm/logs/g3-v3-frameA.jpg /home/huawei/wsm/logs/g3-v3-frameB.jpg 2>/dev/null
  ls -la /home/huawei/wsm/logs/g3-v3-frame*.jpg 2>/dev/null
else
  echo "=== NO FRAME IN THE WINDOW; no input injection, no JPEG evidence ==="
fi
echo "=== G3-V3 DONE $(date '+%F %T %Z') ==="
