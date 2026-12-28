#!/bin/bash
# G3 v7: the loginwindow observation. The display path is fully verified
# (mode 1280x800@128 current+preferred, override file seen, display powered),
# yet nothing composites: WindowServer idle-loops, loginwindow waits with no
# UI resources, and loginwindow's own messages read "<compose failure>".
# One knob changed: the g2-oslog diagnostic job now also dumps
#   launchctl print system/com.apple.WindowServer / .loginwindow
#   (the bootstrap registry view: did the HideUntilCheckIn names check in?)
#   log show --predicate 'subsystem BEGINSWITH com.apple.loginwindow' --info --debug
# Everything else is identical to g3-v6 (v13 image, launchd, Lavapipe,
# WSM_SURFACE_RAM=0, 1280x800@128, 15 Hz, port 8081, --log frames,path).
set -u
LOG=/home/huawei/wsm/logs/g3-v7.log
FULL=/home/huawei/wsm/logs/g3-v7-container.log
IMG=wsm-idroid:gpu-dev
VOL=wsm-macos-data-g3
NAME=wsm-mac-g3
exec > "$LOG" 2>&1
echo "=== G3-V7 CONTROLLED LAUNCH $(date '+%F %T %Z') ==="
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
echo "=== DIAGNOSTIC OUTPUTS (job runs at T+200s) ==="
docker exec "$NAME" sh -c 'wc -l /data/root/g2out/launchctl-ws.txt /data/root/g2out/launchctl-lw.txt /data/root/g2out/oslog-lw.txt /data/root/g2out/oslog-full.txt 2>/dev/null' 2>&1
for f in launchctl-ws.txt launchctl-lw.txt oslog-lw.txt; do
  docker cp "$NAME":/data/root/g2out/$f /home/huawei/wsm/logs/g3-v7-$f 2>/dev/null && echo "copied $f"
done
echo "=== launchctl print WindowServer ==="
head -40 /home/huawei/wsm/logs/g3-v7-launchctl-ws.txt 2>/dev/null
echo "=== launchctl print loginwindow ==="
head -30 /home/huawei/wsm/logs/g3-v7-launchctl-lw.txt 2>/dev/null
echo "=== loginwindow oslog (readable?) ==="
grep -v "compose failure" /home/huawei/wsm/logs/g3-v7-oslog-lw.txt 2>/dev/null | head -25 | cut -c1-240
echo "=== FRAME-SWAP MARKERS ==="
grep -E "framebuffer|frame phase|frame info|first swap|home-cores" "$FULL" | grep -v "framebuffers-most" | head -10 || echo "(no kFrames lines)"
echo "=== STATUS NOW ==="
curl -s -m 5 http://127.0.0.1:8081/api/status; echo
echo "=== G3-V7 DONE $(date '+%F %T %Z') ==="
