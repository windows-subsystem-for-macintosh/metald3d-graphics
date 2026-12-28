#!/bin/bash
# v11: G2 guest tests with the precompiled-metallib binaries (the metallibc route).
# Stage the new binaries into the volume, then run the four tests serially, each as
# the ikernel direct-launch guest process (the v9/v10 model). Everything to the log.
set -u
G2SRC=/home/huawei/wsm/g2-bin
VOL=wsm-macos-data-g3
IMG=wsm-idroid:gpu-dev
NAME=wsm-mac-g2test
LOG=/home/huawei/wsm/logs/g2-v11.log

exec > "$LOG" 2>&1
echo "=== v11 START $(date) ==="

echo "=== COPY BINARIES g2-bin ==="
cp /mnt/c/Users/HUAWEI/g2/metaldev /mnt/c/Users/HUAWEI/g2/metaltri \
   /mnt/c/Users/HUAWEI/g2/metalsurf /mnt/c/Users/HUAWEI/g2/metalfetch "$G2SRC/" || { echo COPY_FAIL; exit 1; }
ls -la "$G2SRC"/metal*

echo "=== STAGE INTO VOLUME ==="
docker run --rm -v "$VOL":/data -v "$G2SRC":/src:ro alpine sh -c '
cp /src/metaldev /src/metaltri /src/metalsurf /src/metalfetch /data/root/usr/local/bin/
chmod 755 /data/root/usr/local/bin/metaldev /data/root/usr/local/bin/metaltri \
      /data/root/usr/local/bin/metalsurf /data/root/usr/local/bin/metalfetch
ls -la /data/root/usr/local/bin/ | grep -E "metal(dev|tri|surf|fetch)"
md5sum /data/root/usr/local/bin/metal*
' 2>&1

run_one() {
  local T=$1 MAXWAIT=$2
  echo "=== RUN $T (max $((MAXWAIT * 10))s) ==="
  docker rm -f "$NAME" >/dev/null 2>&1
  docker run -d --name "$NAME" --platform linux/arm64 \
    --security-opt seccomp=unconfined \
    -e WSM_PROFILE=macos -e WSM_GPU=lavapipe -e IDROID_REFRESH=15 -e WSM_PANEL=1280x800@128 \
    -v "$VOL":/data -p 127.0.0.1:8082:8080 \
    "$IMG" "/usr/local/bin/$T" >/dev/null || { echo "$T: docker run failed"; return; }
  local i ST
  for i in $(seq 1 "$MAXWAIT"); do
    sleep 10
    ST=$(docker inspect -f '{{.State.Status}}' "$NAME" 2>/dev/null)
    [ "$ST" != "running" ] && break
  done
  echo "$T final status: $(docker inspect -f '{{.State.Status}} exit={{.State.ExitCode}}' "$NAME" 2>/dev/null)"
  docker logs "$NAME" 2>&1 | grep -E "^$T:|PROBE|handshake|FATAL|ikernel:" | head -40
  echo "=== $T END ==="
}

run_one metaldev 24
run_one metaltri 120
run_one metalsurf 90
run_one metalfetch 120
echo "=== V11_ALL_DONE $(date) ==="
