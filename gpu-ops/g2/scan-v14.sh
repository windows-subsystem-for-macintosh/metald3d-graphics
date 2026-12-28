#!/bin/bash
# iDroid WSM checkout: original tests, shader build path; Reentrancy; shared cache.
set -u
ID=/home/huawei/wsm/iDroid
VOL=wsm-macos-data-g3
IMG=wsm-idroid:gpu-dev
command -v rg >/dev/null 2>&1 || rg() { grep -rn "$@" 2>/dev/null; }

echo "=== iDROID tests/guest ==="
ls -la "$ID/tests/guest/" 2>/dev/null | head -40
echo "=== metaltri.m library loading (original) ==="
rg -n "metallib|mslsrc|newLibrary|sectcreate|__DATA|__TEXT" "$ID/tests/guest/metaltri.m" 2>/dev/null | head -20
rg -n "metallib|mslsrc|newLibrary|sectcreate" "$ID/tests/guest/metalsurf.m" "$ID/tests/guest/metalfetch.m" "$ID/tests/guest/metaldev.m" 2>/dev/null | head -20
echo "=== how are test shaders built? ==="
ls "$ID/tests/guest/"*.metal 2>/dev/null
grep -rn "metaltri.metal\|\.metallib" "$ID/scripts/" "$ID/Makefile" "$ID/tests/" --include="*.sh" --include="Makefile" --include="*.mk" --include="*.py" 2>/dev/null | head -30
echo "=== test-guest.sh / gpu test scripts ==="
ls "$ID/scripts/" 2>/dev/null | rg -i "test|gpu|metal" | head -20
echo "=== committed metallibs in iDroid ==="
find "$ID" -name "*.metallib" -not -path "*/vendor/*" 2>/dev/null | head -10
echo "=== Reentrancy in whole iDroid tree ==="
rg -rn "Reentrancy" "$ID" 2>/dev/null | head -5
grep -rn "Reentrancy" "$ID/kernel" "$ID/guest" 2>/dev/null | head -5
echo "=== ikernel binary: Reentrancy string? ==="
docker run --rm --entrypoint sh "$IMG" -c '
ls -la /usr/local/bin/ikernel
grep -a -o "Reentrancy[^\"]*" /usr/local/bin/ikernel | head -3
grep -a -c "bootstrap" /usr/local/bin/ikernel | head -1
' 2>&1
echo "=== shared cache hunt (whole /data + image) ==="
docker run --rm -v "$VOL":/data --entrypoint sh "$IMG" -c '
find /data -maxdepth 4 -size +200M 2>/dev/null | head
ls -la /data/ 2>/dev/null
ls /data/firmware/ 2>/dev/null | head
echo "--- image side ---"
find /opt /usr/local -maxdepth 4 -size +100M 2>/dev/null | head
ls /opt/idroid/ 2>/dev/null
' 2>&1
echo "=== Metal framework Libraries dir ==="
docker run --rm -v "$VOL":/data --entrypoint sh "$IMG" -c '
ls -la /data/root/System/Library/Frameworks/Metal.framework/Versions/A/Libraries/ 2>/dev/null | head
ls /data/root/System/Library/Frameworks/Metal.framework/Versions/A/Resources/ 2>/dev/null | head
' 2>&1
echo SCAN4_DONE
