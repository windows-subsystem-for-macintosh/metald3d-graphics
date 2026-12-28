#!/bin/bash
# G3: launch the wsm-mac GPU container on the test volume (MateBook WSL)
set -u
for i in $(seq 1 30); do docker info >/dev/null 2>&1 && break; sleep 2; done
echo "=== WAIT FOR THE VOLUME COPY ==="
for i in $(seq 1 60); do
  if grep -q "COPY_DONE" /home/huawei/wsm/logs/g3-vol-copy.log 2>/dev/null; then break; fi
  sleep 20
done
grep -E "COPY_DONE|[0-9.]+G" /home/huawei/wsm/logs/g3-vol-copy.log 2>/dev/null | tail -2
echo "=== LAUNCH wsm-mac-g3 ==="
if docker ps -a --format '{{.Names}}' | grep -qx wsm-mac-g3; then
  echo "removing an existing wsm-mac-g3 for a fresh run"
  docker rm -f wsm-mac-g3 >/dev/null 2>&1
fi
docker run -d --name wsm-mac-g3 --platform linux/arm64 \
  --security-opt seccomp=unconfined \
  -e WSM_PROFILE=macos -e WSM_GPU=lavapipe -e IDROID_REFRESH=15 -e WSM_PANEL=1280x800@128 \
  -v wsm-macos-data-g3:/data -p 127.0.0.1:8081:8080 \
  wsm-idroid:gpu-dev
echo "=== STARTED; early logs ==="
sleep 25
docker logs wsm-mac-g3 2>&1 | head -30
echo "=== G3_LAUNCH_DONE ==="