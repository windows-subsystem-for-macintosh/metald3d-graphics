#!/bin/bash
# G2 guest test run (MateBook WSL, Ubuntu-24.04).
# Stages the Mac-built test binaries into the g3 volume's rootfs, injects one-boot
# launchd jobs (test-audio.sh pattern), (re)starts wsm-mac-g3, collects the logs.
# Prereq: binaries at /home/huawei/wsm/g2-bin/ (copy from /mnt/c/Users/HUAWEI/g2/).
set -u
G2SRC=/home/huawei/wsm/g2-bin
VOL=wsm-macos-data-g3
IMG=wsm-idroid:gpu-dev
CONT=wsm-mac-g3

for i in $(seq 1 30); do docker info >/dev/null 2>&1 && break; sleep 2; done
docker info >/dev/null 2>&1 || { echo "DOCKER_DOWN"; exit 1; }

echo "=== STAGE BINARIES INTO VOLUME ==="
docker run --rm -v "$VOL":/data -v "$G2SRC":/src:ro alpine sh -c '
mkdir -p /data/root/usr/local/bin
cp /src/metaldev /src/metaltri /src/metalsurf /src/metalfetch /data/root/usr/local/bin/
chmod +x /data/root/usr/local/bin/metaldev /data/root/usr/local/bin/metaltri \
      /data/root/usr/local/bin/metalsurf /data/root/usr/local/bin/metalfetch
ls -la /data/root/usr/local/bin/ | grep -E "metal(dev|tri|surf|fetch)"
' 2>&1

echo "=== BUNDLE CHECK (g3 volume) ==="
docker run --rm -v "$VOL":/data alpine sh -c '
ls /data/root/System/Library/Extensions/ 2>/dev/null | grep -i reims || echo NO_BUNDLE_IN_G3
' 2>&1

echo "=== INJECT LAUNCHD JOBS (one boot) ==="
docker run --rm -i --entrypoint python3 -v "$VOL":/data "$IMG" - <<'PY'
import plistlib, os
CACHE = "/data/root/System/Library/xpc/launchd.plist"
if not os.path.exists(CACHE):
    print("NO_LAUNCHD_CACHE at", CACHE)
    raise SystemExit(1)
cache = plistlib.load(open(CACHE, "rb"))
if not os.path.exists(CACHE + ".g2orig"):
    plistlib.dump(cache, open(CACHE + ".g2orig", "wb"), fmt=plistlib.FMT_BINARY)
ld = cache.setdefault("LaunchDaemons", {})
tests = [
    ("g2-metaldev",  "sleep 15; exec /usr/local/bin/metaldev",  15),
    ("g2-metaltri",  "sleep 45; exec /usr/local/bin/metaltri",  45),
    ("g2-metalsurf", "sleep 75; exec /usr/local/bin/metalsurf", 75),
    ("g2-metalfetch","sleep 105; exec /usr/local/bin/metalfetch", 105),
]
for label, shcmd, _delay in tests:
    key = "/System/Library/LaunchDaemons/dev.idroid.%s.plist" % label
    ld[key] = {
        "Label": "dev.idroid.%s" % label,
        "RunAtLoad": True,
        "POSIXSpawnType": "Interactive",
        "ProgramArguments": ["/bin/sh", "-c", shcmd],
        "StandardOutPath": "/private/var/tmp/%s.log" % label,
        "StandardErrorPath": "/private/var/tmp/%s.log" % label,
    }
plistlib.dump(cache, open(CACHE, "wb"), fmt=plistlib.FMT_BINARY)
print("JOBS_INJECTED", len(ld))
PY

echo "=== RESTART CONTAINER ==="
docker rm -f "$CONT" >/dev/null 2>&1
docker run -d --name "$CONT" --platform linux/arm64 \
  --security-opt seccomp=unconfined \
  -e WSM_PROFILE=macos -e WSM_GPU=lavapipe -e IDROID_REFRESH=15 -e WSM_PANEL=1280x800@128 \
  -v "$VOL":/data -p 127.0.0.1:8081:8080 \
  "$IMG" >/dev/null && echo CONTAINER_STARTED

echo "=== WAIT FOR BOOT + JOBS (up to 6 min) ==="
for i in $(seq 1 36); do
  sleep 10
  N=$(docker run --rm -v "$VOL":/data alpine sh -c 'ls /data/root/private/var/tmp/g2-*.log 2>/dev/null | wc -l' 2>/dev/null || echo 0)
  DONE=$(docker run --rm -v "$VOL":/data alpine sh -c 'grep -l done /data/root/private/var/tmp/g2-*.log 2>/dev/null | wc -l' 2>/dev/null || echo 0)
  echo "t=$((i*10))s logs=$N done=$DONE"
  [ "$DONE" -ge 4 ] && break
  # also break if the container died
  docker ps --format '{{.Names}}' | grep -qx "$CONT" || { echo CONTAINER_EXITED; docker logs --tail 15 "$CONT" 2>&1; break; }
done

echo "=== COLLECT LOGS ==="
docker run --rm -v "$VOL":/data alpine sh -c '
for f in /data/root/private/var/tmp/g2-metaldev.log /data/root/private/var/tmp/g2-metaltri.log \
         /data/root/private/var/tmp/g2-metalsurf.log /data/root/private/var/tmp/g2-metalfetch.log; do
  echo "--- $f"; cat "$f" 2>/dev/null || echo "(missing)"
done' 2>&1

echo "=== RESTORE LAUNCHD CACHE ==="
docker run --rm -i --entrypoint python3 -v "$VOL":/data "$IMG" - <<'PY'
import plistlib, os, shutil
CACHE = "/data/root/System/Library/xpc/launchd.plist"
if os.path.exists(CACHE + ".g2orig"):
    shutil.copy(CACHE + ".g2orig", CACHE)
    os.remove(CACHE + ".g2orig")
    print("CACHE_RESTORED")
else:
    print("NO_BACKUP")
PY
echo "=== G2_GUEST_DONE ==="
