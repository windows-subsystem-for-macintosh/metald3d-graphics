#!/bin/bash
# G3 v4: the review's row-1 follow-up — WindowServer started but no swap.
# One knob changed from g3-v3: the ikernel log configuration. Everything
# else is the fixed setup (v13 image, launchd, Lavapipe, WSM_SURFACE_RAM=0,
# 1280x800@128, 15 Hz, port 8081, ~270 s window + extension).
#   IDROID_ARGS="--log frames,enter,missing --only WindowServer,loginwindow"
# gives the guest-side evidence the review asks for: the first failing IOKit
# request (missing), and the trap sequence WindowServer/loginwindow end with
# (enter — a call entered and never completed is the blocking point, the
# §23.11 technique). The extension heuristic counts only real render
# activity (the periodic reims-vgpu stat lines no longer count).
set -u
LOG=/home/huawei/wsm/logs/g3-v4.log
FULL=/home/huawei/wsm/logs/g3-v4-container.log
IMG=wsm-idroid:gpu-dev
VOL=wsm-macos-data-g3
NAME=wsm-mac-g3
exec > "$LOG" 2>&1
echo "=== G3-V4 CONTROLLED LAUNCH $(date '+%F %T %Z') ==="
echo "image: $(docker images --no-trunc --format '{{.ID}}' "$IMG" | head -1)"
echo "volume holders before launch: $(docker ps -a --filter volume="$VOL" --format '{{.Names}}:{{.Status}}' | tr '\n' ' ')"
docker rm -f "$NAME" >/dev/null 2>&1
docker run -d --name "$NAME" --platform linux/arm64 \
  --security-opt seccomp=unconfined \
  -e WSM_PROFILE=macos -e WSM_GPU=lavapipe -e WSM_SURFACE_RAM=0 \
  -e IDROID_REFRESH=15 -e WSM_PANEL=1280x800@128 \
  -e IDROID_ARGS="--log frames,enter,missing --only WindowServer,loginwindow" \
  -v "$VOL":/data -p 127.0.0.1:8081:8080 \
  "$IMG" >/dev/null
CID=$(docker inspect -f '{{.Id}}' "$NAME")
echo "launched $(date '+%F %T %Z') container=${CID:0:12} env: WSM_GPU=lavapipe WSM_SURFACE_RAM=0 IDROID_REFRESH=15 WSM_PANEL=1280x800@128 IDROID_ARGS=--log-frames-enter-missing-only-WS-LW"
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
RECENT=$(docker logs --since 60s "$NAME" 2>&1 | grep "reims-vgpu" | grep -vcE "passes over|degradation counts" || true)
if [ -z "$FIRST_FRAME" ] && [ "${RECENT:-0}" -gt 0 ]; then
  echo "--- extending: ${RECENT} real reims-vgpu activity lines in the last 60 s, no frame yet ---"
  docker logs --since 60s "$NAME" 2>&1 | grep "reims-vgpu" | grep -vE "passes over|degradation counts" | tail -3
  for i in $(seq 25 36); do sleep 10; round "$i"; done
fi
echo "=== FULL LOG CAPTURE ==="
docker logs "$NAME" > "$FULL" 2>&1
echo "container log lines: $(wc -l < "$FULL") -> $FULL"
echo "=== RESTART / HANDSHAKE COUNT ==="
echo "handshake-passed lines: $(grep -c 'handshake passed' "$FULL")"
echo "restartcount: $(docker inspect -f '{{.RestartCount}}' "$NAME")"
echo "=== MISSING (unimplemented requests) ==="
grep -viE "passes over|degradation counts" "$FULL" | grep -iE "missing|IOConnectTrap|fcntl cmd|ioctl |unsupported|not implemented" | head -25
echo "=== ENTER-LINE COUNT ==="
grep -c "] > " "$FULL" 2>/dev/null || echo 0
echo "=== LAST ENTER LINES (the blocking point is the last entered, uncompleted call) ==="
grep "] > " "$FULL" 2>/dev/null | tail -25
echo "=== FRAME-SWAP MARKERS (--log frames) ==="
grep -E "framebuffer|frame phase|frame info|first swap|home-cores" "$FULL" | grep -v "framebuffers-most" | head -20 || echo "(no kFrames lines)"
echo "=== PROCESS TALLY ==="
docker exec "$NAME" sh -c 'for f in /proc/[0-9]*/comm; do cat "$f" 2>/dev/null; done | sort | uniq -c | sort -rn | head -15' 2>&1
echo "=== STATUS NOW ==="
curl -s -m 5 http://127.0.0.1:8081/api/status; echo
if [ -n "$FIRST_FRAME" ]; then
  echo "=== INPUT INJECTION (first frame at $FIRST_FRAME) ==="
  curl -s -m 5 -X POST -H 'Content-Type: application/json' -d '{"phase":0,"x":0.5,"y":0.62}' http://127.0.0.1:8081/api/touch >/dev/null; echo "touch-down sent $(date '+%T')"
  sleep 1
  curl -s -m 5 -X POST -H 'Content-Type: application/json' -d '{"phase":2,"x":0.5,"y":0.62}' http://127.0.0.1:8081/api/touch >/dev/null; echo "touch-up sent $(date '+%T')"
  sleep 15
  echo "status after input: $(curl -s -m 5 http://127.0.0.1:8081/api/status)"
  curl -s -m 10 http://127.0.0.1:8081/frame.jpg -o /home/huawei/wsm/logs/g3-v4-frameA.jpg
  echo "frameA: $(curl -s -m 5 http://127.0.0.1:8081/api/status)"
  sleep 12
  curl -s -m 10 http://127.0.0.1:8081/frame.jpg -o /home/huawei/wsm/logs/g3-v4-frameB.jpg
  echo "frameB: $(curl -s -m 5 http://127.0.0.1:8081/api/status)"
  md5sum /home/huawei/wsm/logs/g3-v4-frameA.jpg /home/huawei/wsm/logs/g3-v4-frameB.jpg 2>/dev/null
else
  echo "=== NO FRAME IN THE WINDOW; no input injection, no JPEG evidence ==="
fi
echo "=== G3-V4 DONE $(date '+%F %T %Z') ==="
