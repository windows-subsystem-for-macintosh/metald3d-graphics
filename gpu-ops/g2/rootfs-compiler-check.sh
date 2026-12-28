#!/bin/bash
# Check the macOS rootfs for a runtime Metal shader compiler (MateBook WSL)
for i in $(seq 1 30); do docker info >/dev/null 2>&1 && break; sleep 2; done
docker run --rm -v wsm-macos-data:/data:ro alpine sh -c '
echo "=== COMPILER-LIKE BINARIES ==="
find /data/root/System/Library /data/root/usr/libexec /data/root/usr/bin -maxdepth 4 \( -iname "*metalcompil*" -o -iname "*metal*compil*" -o -iname "*shadercompil*" \) 2>/dev/null | head -10
echo "=== METALLIB/METAL TOOL BINARIES ==="
find /data/root/usr/bin /data/root/usr/libexec -maxdepth 2 -iname "*metal*" 2>/dev/null | head -10
echo "=== LAUNCHD SERVICES (metal/compiler) ==="
ls /data/root/System/Library/LaunchDaemons/ 2>/dev/null | grep -i -E "metal|shader|compil" | head -8
ls /data/root/System/Library/LaunchAgents/ 2>/dev/null | grep -i -E "metal|shader|compil" | head -8
echo "=== FRAMEWORK METAL CONTENTS ==="
ls /data/root/System/Library/Frameworks/Metal.framework/ 2>/dev/null | head -8
ls /data/root/System/Library/PrivateFrameworks/ 2>/dev/null | grep -i -E "metal|shader" | head -8
echo "=== ROOTFS_CHECK_DONE ==="
' 2>&1