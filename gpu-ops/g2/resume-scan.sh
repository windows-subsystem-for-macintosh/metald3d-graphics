#!/bin/bash
# G2/G3 resume status scan — runs on the DEV machine (DESKTOP-L2296CT WSL).
# One shot: probes the MateBook (docker/volumes/containers) and the MacBook
# (MetalToolchain, .aar download, test builds). Payloads follow the lesson
# from §20.1: anything with ; $() $var goes through a script file, never an
# inline remote command string.
set -u
MB=HUAWEI@192.168.5.247
MAC=bytedance@192.168.5.225
SSH_OPTS="-o ConnectTimeout=12 -o BatchMode=yes -o StrictHostKeyChecking=accept-new"

cat > /tmp/resume-scan-mb.sh <<'PAYLOAD_MB'
#!/bin/bash
# Runs inside the MateBook WSL (Ubuntu-24.04)
echo "=== DATE ==="; date
echo "=== DOCKER PS ==="
docker ps -a --format '{{.Names}}\t{{.Status}}\t{{.Image}}' 2>&1 | head -10
echo "=== VOLUMES ==="
docker volume ls --format '{{.Name}}' 2>&1 | head -10
echo "=== VOLCOPY LOG (g3) ==="
tail -4 /home/huawei/wsm/logs/g3-vol-copy.log 2>/dev/null || echo "(no g3-vol-copy.log)"
echo "=== G3 RUN LOG ==="
tail -8 /home/huawei/wsm/logs/g3-run.log 2>/dev/null || echo "(no g3-run.log)"
echo "=== BUNDLE IN wsm-macos-data ==="
for i in $(seq 1 15); do docker info >/dev/null 2>&1 && break; sleep 2; done
timeout 90 docker run --rm -v wsm-macos-data:/data:ro alpine sh -c '
ls /data/root/System/Library/Extensions/ 2>/dev/null | grep -i -E "reims|rgfx" || echo "(no reims/rgfx in SLE)"
ls -la /data/root/System/Library/Extensions/reims-graphics.bundle/Contents/MacOS/ 2>/dev/null
ls /data/root/System/Library/Extensions/reims-graphics.bundle.prev 2>/dev/null && echo "(.prev backup exists)"
' 2>&1 | head -10
echo "=== G3 VOLUME SIZE ==="
timeout 120 docker run --rm -v wsm-macos-data-g3:/data:ro alpine du -sh /data 2>/dev/null || echo "(wsm-macos-data-g3 missing or du timed out)"
echo "=== WSM-MAC-G3 LOGS ==="
docker logs --tail 25 wsm-mac-g3 2>&1 | head -30 || true
echo "=== BUILDER CONTAINER ==="
docker ps -a --format '{{.Names}} {{.Status}}' 2>/dev/null | grep -i builder || echo "(no builder container)"
echo "=== DISK ==="
df -h / | tail -1
echo "=== SCAN_MB_DONE ==="
PAYLOAD_MB

cat > /tmp/resume-scan-mac.sh <<'PAYLOAD_MAC'
#!/bin/bash
# Runs on the MacBook (bytedance@192.168.5.225)
echo "=== DATE ==="; date
echo "=== METAL TOOLCHAIN COMPONENT ==="
xcodebuild -showComponent MetalToolchain -json 2>&1 | head -6
xcrun -sdk macosx metal --version 2>&1 | head -2
echo "=== AAR DOWNLOAD STATE ==="
ls -la ~/metal-toolchain.aar 2>/dev/null || echo "(no ~/metal-toolchain.aar)"
tail -2 ~/metal-dl3.log ~/metal-dl4.log 2>/dev/null | head -6
echo "=== EXTRACTED COMPONENT ==="
ls ~/metal-component 2>/dev/null | head -5 || echo "(no ~/metal-component)"
echo "=== TEST BUILD LOG ==="
tail -10 ~/wsm-gpu-tests.log 2>/dev/null || echo "(no wsm-gpu-tests.log)"
echo "=== BUNDLE BUILD LOG ==="
tail -4 ~/wsm-gpu-bundle.log 2>/dev/null || echo "(no wsm-gpu-bundle.log)"
echo "=== BUILD DIR ==="
ls ~/wsm-gpu-build/ 2>/dev/null | head -8
ls -la ~/wsm-gpu-build/metaldev ~/wsm-gpu-build/metaltri ~/wsm-gpu-build/metalsurf ~/wsm-gpu-build/metalfetch 2>/dev/null | head -6
echo "=== REFERENCE OUTPUTS ==="
ls -la ~/wsm-gpu-build/ref-metal*.txt 2>/dev/null || echo "(no ref outputs)"
tail -6 ~/wsm-gpu-build/ref-metaltri.txt 2>/dev/null
echo "=== ACTIVE PROCS ==="
ps -eo pid,etime,comm | grep -E "curl|clang|make|xcodebuild|akd" | grep -v grep | head -5
echo "=== SCAN_MAC_DONE ==="
PAYLOAD_MAC

echo "########## PART 1: MATEBOOK ($MB) ##########"
if scp -O $SSH_OPTS /tmp/resume-scan-mb.sh "$MB":resume-scan-mb.sh >/dev/null 2>&1; then
  timeout 300 ssh $SSH_OPTS "$MB" "wsl.exe -d Ubuntu-24.04 -- bash /mnt/c/Users/HUAWEI/resume-scan-mb.sh" 2>&1 | iconv -f UTF-16LE -t UTF-8 2>/dev/null || \
  timeout 300 ssh $SSH_OPTS "$MB" "wsl.exe -d Ubuntu-24.04 -- bash /mnt/c/Users/HUAWEI/resume-scan-mb.sh" 2>&1
else
  echo "MATEBOOK_UNREACHABLE (scp failed)"
fi

echo
echo "########## PART 2: MACBOOK ($MAC) ##########"
if scp -O $SSH_OPTS /tmp/resume-scan-mac.sh "$MAC":resume-scan-mac.sh >/dev/null 2>&1; then
  timeout 180 ssh $SSH_OPTS "$MAC" "bash ~/resume-scan-mac.sh" 2>&1
else
  echo "MACBOOK_UNREACHABLE (scp failed)"
fi
echo
echo "SCAN_ALL_DONE"
