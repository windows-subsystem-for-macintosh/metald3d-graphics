#!/bin/bash
# v12: install the RGFX_EMBED_TURN bundle into the g3 volume, rerun metalsurf
# (the rotation fix verification). Everything to the log.
set -u
VOL=wsm-macos-data-g3
IMG=wsm-idroid:gpu-dev
NAME=wsm-mac-g2test
LOG=/home/huawei/wsm/logs/g2-v12.log

exec > "$LOG" 2>&1
echo "=== v12 START $(date) ==="

echo "=== INSTALL BUNDLE (backup current as .prev3) ==="
docker run --rm -v "$VOL":/data -v /mnt/c/Users/HUAWEI:/src:ro alpine sh -c '
set -e
EXT=/data/root/System/Library/Extensions
B="$EXT/reims-graphics.bundle"
ls -la "$EXT/" | grep -i reims || true
if [ -d "$B" ] && [ ! -d "$B.prev3" ]; then cp -a "$B" "$B.prev3"; echo "backed up as .prev3"; fi
rm -rf /tmp/bundle-new
mkdir -p /tmp/bundle-new
tar -xzf /src/reims-graphics3.tgz -C /tmp/bundle-new
rm -rf "$B"
cp -R /tmp/bundle-new/reims-graphics.bundle "$EXT/"
echo "--- installed ---"
ls "$EXT/reims-graphics.bundle/Contents/"
ls -la "$EXT/reims-graphics.bundle/Contents/MacOS/"
head -c 4 "$EXT/reims-graphics.bundle/Contents/MacOS/reims-graphics" | od -An -tx1 | head -1
' 2>&1

echo "=== RERUN metalsurf ==="
docker rm -f "$NAME" >/dev/null 2>&1
docker run -d --name "$NAME" --platform linux/arm64 \
  --security-opt seccomp=unconfined \
  -e WSM_PROFILE=macos -e WSM_GPU=lavapipe -e IDROID_REFRESH=15 -e WSM_PANEL=1280x800@128 \
  -v "$VOL":/data -p 127.0.0.1:8082:8080 \
  "$IMG" "/usr/local/bin/metalsurf" >/dev/null || { echo "docker run failed"; exit 1; }
for i in $(seq 1 90); do
  sleep 10
  ST=$(docker inspect -f '{{.State.Status}}' "$NAME" 2>/dev/null)
  [ "$ST" != "running" ] && break
done
echo "metalsurf final status: $(docker inspect -f '{{.State.Status}} exit={{.State.ExitCode}}' "$NAME" 2>/dev/null)"
docker logs "$NAME" 2>&1 | grep -E "^metalsurf:|RGFX|turn|PROBE|handshake|FATAL|ikernel:" | head -60
echo "=== V12_DONE $(date) ==="
