#!/bin/bash
# Post-reboot state scan: docker, v10 results, g3 volume, launchd cache, MTLCompilerService.
set -u
echo "=== UPTIME ==="
uptime
echo "=== DOCKER ==="
docker ps -a --format '{{.Names}} | {{.Status}} | {{.Image}}' 2>&1
docker volume ls 2>&1 | grep -i wsm
echo "=== WSM DIR ==="
ls -la /home/huawei/wsm/ 2>/dev/null | head -20
echo "=== LOGS (tail of each g2-v*.log) ==="
for f in /home/huawei/wsm/logs/g2-v*.log; do
  [ -f "$f" ] || continue
  echo "--- $f (last 15 lines) ---"
  tail -15 "$f"
done 2>/dev/null | tail -80
echo "=== G3 VOLUME: test binaries ==="
docker run --rm -v wsm-macos-data-g3:/data alpine sh -c '
ls -la /data/root/usr/local/bin/ 2>/dev/null | head -25
echo "--- default.metallib ---"
ls -la /data/root/usr/libexec/default.metallib 2>/dev/null || echo NO_DEFAULT_METALLIB
' 2>&1
echo "=== G3 VOLUME: launchd cache compiler entries ==="
docker run --rm -v wsm-macos-data-g3:/data alpine sh -c '
ls -la /data/root/System/Library/xpc/ 2>/dev/null
for f in /data/root/System/Library/xpc/launchd.plist /data/root/System/Library/xpc/launchd.plist.orig; do
  [ -f "$f" ] || continue
  echo "--- $f ---"
  tr -c "[:print:]" "\n" < "$f" | grep -i -E "compiler|metal" | sort -u | head -20
done' 2>&1
echo "=== MTLCompilerService.xpc ==="
docker run --rm -v wsm-macos-data-g3:/data alpine sh -c '
X=/data/root/System/Library/Frameworks/Metal.framework/Versions/A/XPCServices
ls -la "$X/" 2>/dev/null || echo NO_XPCSERVICES_DIR
find "$X" -maxdepth 3 2>/dev/null | head -20
P="$X/MTLCompilerService.xpc/Contents/Info.plist"
[ -f "$P" ] && { echo "--- Info.plist (printable) ---"; tr -c "[:print:]" "\n" < "$P" | grep -v "^$" | head -60; }
' 2>&1
echo "=== REENTRANCY STRING IN ROOTFS (dyld shared cache, targeted) ==="
docker run --rm -v wsm-macos-data-g3:/data alpine sh -c '
C=/data/root/System/Library/dyld/dyld_shared_cache_arm64e
[ -f "$C" ] && { ls -la "$C"; } || echo NO_SHARED_CACHE
' 2>&1
echo SCAN_DONE
