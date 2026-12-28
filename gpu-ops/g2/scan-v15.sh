#!/bin/bash
# Remaining probes: scripts list, committed metallibs, Reentrancy origins, shared cache,
# Metal framework layout, original metalsurf/metalfetch loading.
set -u
ID=/home/huawei/wsm/iDroid
VOL=wsm-macos-data-g3
IMG=wsm-idroid:gpu-dev

echo "=== iDROID scripts (test/gpu/metal) ==="
ls "$ID/scripts/" | grep -i -E "test|gpu|metal" | head -20
echo "=== committed metallibs in iDroid (no vendor) ==="
find "$ID" -name "*.metallib" -not -path "*/vendor/*" 2>/dev/null | head -10
echo "=== Reentrancy: iDroid kernel+guest ==="
grep -rn "Reentrancy" "$ID/kernel" "$ID/guest" 2>/dev/null | head -5
echo "(end)"
echo "=== ikernel binary: Reentrancy? ==="
docker run --rm --entrypoint sh "$IMG" -c '
grep -a -o "Reentrancy[^\"]*" /usr/local/bin/ikernel | head -3
echo "---bootstrap strings---"
grep -a -o "bootstrap[a-z_]*" /usr/local/bin/ikernel | sort -u | head -10
' 2>&1
echo "=== shared cache: preboot cryptex ==="
docker run --rm -v "$VOL":/data --entrypoint sh "$IMG" -c '
ls /data/root/private/preboot/ 2>/dev/null
find /data/root/private/preboot -maxdepth 8 -name "*dyld*" 2>/dev/null | head -5
find /data/root/private/preboot -maxdepth 9 -type f -size +100M 2>/dev/null | head -5
ls -la /data/root/private/preboot/Cryptexes/OS/System/Library/Caches/com.apple.dyld/ 2>/dev/null | head -10
' 2>&1
echo "=== Metal framework layout ==="
docker run --rm -v "$VOL":/data --entrypoint sh "$IMG" -c '
ls /data/root/System/Library/Frameworks/Metal.framework/Versions/A/Libraries/ 2>/dev/null | head
ls /data/root/System/Library/Frameworks/Metal.framework/Versions/A/Resources/ 2>/dev/null | head
ls -la /data/root/System/Library/Frameworks/Metal.framework/Versions/ 2>/dev/null
' 2>&1
echo "=== original metalsurf/metalfetch loading ==="
grep -n "getsectiondata\|newLibrary\|metallib\|mslsrc" "$ID/tests/guest/metalsurf.m" "$ID/tests/guest/metalfetch.m" 2>/dev/null | head -20
echo "=== build-guest.sh head (shader build + test list) ==="
sed -n '1,60p' "$ID/scripts/build-guest.sh"
echo SCAN5_DONE
