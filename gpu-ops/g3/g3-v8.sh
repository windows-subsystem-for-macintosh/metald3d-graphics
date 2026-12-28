#!/bin/bash
# G3 v8: the design doc's Gpu.java cross-check — "核对 Gpu.java 的 macOS 渲染
# 环境，按需对照 CA_DISABLE_COMPUTE_BLUR 等参数". The upstream Android launcher
# passes the guest a rendering environment the WSM entrypoint never sends:
#   RB_DISABLE_GPU=1 (RenderBox GPU off; Gpu.java picks 0/1 by probe)
#   CA_DISABLE_COMPUTE_BLUR=1 CA_DISABLE_BACKDROP_COMPUTE=1
#   CA_DISABLE_COMPUTE_COPY_BASE_MIP=1 CA_DISABLE_COMPUTE_DOWNSAMPLE_BLUR=1
# One knob changed from g3-v7: IDROID_ARGS carries those -e variables (the
# entrypoint word-splits IDROID_ARGS into ikernel; -e KEY=VALUE is ikernel's
# guest-environment flag). Everything else identical (v13 image, launchd,
# Lavapipe, WSM_SURFACE_RAM=0, 1280x800@128, 15 Hz, port 8081, the extended
# oslog job). On the first frame: inject a touch click, keep polling, save two
# JPEGs with their frame numbers (the review's acceptance evidence).
set -u
LOG=/home/huawei/wsm/logs/g3-v8.log
FULL=/home/huawei/wsm/logs/g3-v8-container.log
IMG=wsm-idroid:gpu-dev
VOL=wsm-macos-data-g3
NAME=wsm-mac-g3
exec > "$LOG" 2>&1
echo "=== G3-V8 CONTROLLED LAUNCH $(date '+%F %T %Z') ==="
echo "image: $(docker images --no-trunc --format '{{.ID}}' "$IMG" | head -1)"
docker rm -f "$NAME" >/dev/null 2>&1
docker run -d --name "$NAME" --platform linux/arm64 \
  --security-opt seccomp=unconfined \
  -e WSM_PROFILE=macos -e WSM_GPU=lavapipe -e WSM_SURFACE_RAM=0 \
  -e IDROID_REFRESH=15 -e WSM_PANEL=1280x800@128 \
  -e IDROID_ARGS="--log frames -e RB_DISABLE_GPU=1 -e CA_DISABLE_COMPUTE_BLUR=1 -e CA_DISABLE_BACKDROP_COMPUTE=1 -e CA_DISABLE_COMPUTE_COPY_BASE_MIP=1 -e CA_DISABLE_COMPUTE_DOWNSAMPLE_BLUR=1" \
  -v "$VOL":/data -p 127.0.0.1:8081:8080 \
  "$IMG" >/dev/null
CID=$(docker inspect -f '{{.Id}}' "$NAME")
echo "launched $(date '+%F %T %Z') container=${CID:0:12}"
echo "ikernel cmdline (verify -e arrived):"
sleep 3
docker exec "$NAME" sh -c 'for f in /proc/[0-9]*/cmdline; do c=$(tr "\0" " " < "$f" 2>/dev/null); case "$c" in *launchd*) echo "$c"; break;; esac; done' 2>&1 | head -2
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
echo "=== FULL LOG CAPTURE ==="
docker logs "$NAME" > "$FULL" 2>&1
echo "container log lines: $(wc -l < "$FULL")"
echo "=== FRAME-SWAP MARKERS ==="
grep -E "framebuffer|frame phase|frame info|first swap|home-cores" "$FULL" | grep -v "framebuffers-most" | head -15 || echo "(no kFrames lines)"
echo "=== PROCESS TALLY ==="
docker exec "$NAME" sh -c 'for f in /proc/[0-9]*/comm; do cat "$f" 2>/dev/null; done | sort | uniq -c | sort -rn | head -12' 2>&1
echo "=== STATUS NOW ==="
curl -s -m 5 http://127.0.0.1:8081/api/status; echo
if [ -n "$FIRST_FRAME" ]; then
  echo "=== INPUT INJECTION (first frame at $FIRST_FRAME) ==="
  curl -s -m 5 -X POST -H 'Content-Type: application/json' -d '{"phase":0,"x":0.5,"y":0.62}' http://127.0.0.1:8081/api/touch >/dev/null; echo "touch-down $(date '+%T')"
  sleep 1
  curl -s -m 5 -X POST -H 'Content-Type: application/json' -d '{"phase":2,"x":0.5,"y":0.62}' http://127.0.0.1:8081/api/touch >/dev/null; echo "touch-up $(date '+%T')"
  sleep 15
  echo "status after input: $(curl -s -m 5 http://127.0.0.1:8081/api/status)"
  echo "=== FRAME EVIDENCE ==="
  curl -s -m 10 http://127.0.0.1:8081/frame.jpg -o /home/huawei/wsm/logs/g3-v8-frameA.jpg
  echo "frameA: $(curl -s -m 5 http://127.0.0.1:8081/api/status)"
  sleep 12
  curl -s -m 10 http://127.0.0.1:8081/frame.jpg -o /home/huawei/wsm/logs/g3-v8-frameB.jpg
  echo "frameB: $(curl -s -m 5 http://127.0.0.1:8081/api/status)"
  md5sum /home/huawei/wsm/logs/g3-v8-frameA.jpg /home/huawei/wsm/logs/g3-v8-frameB.jpg 2>/dev/null
  ls -la /home/huawei/wsm/logs/g3-v8-frame*.jpg 2>/dev/null
else
  echo "=== NO FRAME IN THE WINDOW; no input injection, no JPEG evidence ==="
fi
echo "=== G3-V8 DONE $(date '+%F %T %Z') ==="
