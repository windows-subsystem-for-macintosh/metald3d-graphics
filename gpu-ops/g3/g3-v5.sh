#!/bin/bash
# G3 v5: the guest-side observation gap. The g2-oslog job captured only
# "RGFX" messages, so WindowServer/SkyLight/loginwindow were never seen — the
# "no SkyLight timeout" reading rested on filtered data. One change: the job
# now also writes the full log (oslog-full.txt). Everything else is identical
# to g3-v4 (v13 image, launchd, Lavapipe, WSM_SURFACE_RAM=0, 1280x800@128,
# 15 Hz, port 8081, the same ikernel log configuration for continuity).
set -u
LOG=/home/huawei/wsm/logs/g3-v5.log
FULL=/home/huawei/wsm/logs/g3-v5-container.log
IMG=wsm-idroid:gpu-dev
VOL=wsm-macos-data-g3
NAME=wsm-mac-g3
exec > "$LOG" 2>&1
echo "=== G3-V5 CONTROLLED LAUNCH $(date '+%F %T %Z') ==="
echo "image: $(docker images --no-trunc --format '{{.ID}}' "$IMG" | head -1)"
docker rm -f "$NAME" >/dev/null 2>&1
docker run -d --name "$NAME" --platform linux/arm64 \
  --security-opt seccomp=unconfined \
  -e WSM_PROFILE=macos -e WSM_GPU=lavapipe -e WSM_SURFACE_RAM=0 \
  -e IDROID_REFRESH=15 -e WSM_PANEL=1280x800@128 \
  -e IDROID_ARGS="--log frames,enter,missing --only WindowServer,loginwindow" \
  -v "$VOL":/data -p 127.0.0.1:8081:8080 \
  "$IMG" >/dev/null
CID=$(docker inspect -f '{{.Id}}' "$NAME")
echo "launched $(date '+%F %T %Z') container=${CID:0:12}"
echo "=== PLIST IN EFFECT (via the new container) ==="
docker exec -i "$NAME" python3 - <<'PYEOF'
import plistlib
d = plistlib.load(open("/data/root/System/Library/LaunchDaemons/dev.idroid.g2-oslog.plist", "rb"))
print(d["ProgramArguments"][2])
PYEOF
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
echo "=== OSLOG OUTPUTS (job runs at T+200s) ==="
docker exec "$NAME" sh -c 'ls -la /data/root/g2out/oslog-full.txt /data/root/g2out/oslog2.txt 2>/dev/null; wc -l /data/root/g2out/oslog-full.txt /data/root/g2out/oslog2.txt 2>/dev/null' 2>&1
docker cp "$NAME":/data/root/g2out/oslog-full.txt /home/huawei/wsm/logs/g3-v5-oslog-full.txt 2>/dev/null && echo "copied oslog-full -> /home/huawei/wsm/logs/g3-v5-oslog-full.txt"
echo "=== OSLOG-FULL: WindowServer/SkyLight/loginwindow/display lines ==="
grep -iE "WindowServer|SkyLight|loginwindow|IOMobileFramebuffer|framebuffer|display|CoreDisplay" /home/huawei/wsm/logs/g3-v5-oslog-full.txt 2>/dev/null | grep -v "RGFX:" | head -40
echo "=== OSLOG-FULL: error/timeout/fail lines ==="
grep -iE "error|timeout|fail|crash|abort|denied|refus" /home/huawei/wsm/logs/g3-v5-oslog-full.txt 2>/dev/null | grep -v "RGFX:" | head -30
echo "=== FRAME-SWAP MARKERS ==="
grep -E "framebuffer|frame phase|frame info|first swap|home-cores" "$FULL" | grep -v "framebuffers-most" | head -10 || echo "(no kFrames lines)"
echo "=== STATUS NOW ==="
curl -s -m 5 http://127.0.0.1:8081/api/status; echo
echo "=== G3-V5 DONE $(date '+%F %T %Z') ==="
