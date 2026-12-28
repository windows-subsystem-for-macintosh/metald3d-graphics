#!/bin/bash
# G0.3 compute probe + macOS volume readiness (runs in MateBook WSL)
export DEBIAN_FRONTEND=noninteractive
echo "=== BUILD DEPS ==="
sudo apt-get install -y -qq --no-install-recommends build-essential libvulkan-dev 2>&1 | tail -2
gcc --version | head -1
echo "=== COMPILE SHADER ==="
cd /tmp || exit 1
SRC=/mnt/c/Users/HUAWEI
glslangValidator -V "$SRC/compute.add.comp" -o /tmp/compute.add.spv && echo SPV_OK
echo "=== COMPILE PROBE ==="
gcc -std=c11 -O2 -Wall -Wextra -o /tmp/compute_probe "$SRC/compute_probe.c" -lvulkan && echo PROBE_BUILD_OK
echo "=== RUN PROBE ==="
/tmp/compute_probe /tmp/compute.add.spv 2>&1
echo "=== VULKANINFO DEVICES ==="
vulkaninfo 2>&1 | sed -n '/Devices:/,$p' | head -80
echo "=== MACOS VOLUME CHECK ==="
docker run --rm -v wsm-macos-data:/data alpine sh -c 'ls /data/ 2>&1; echo ---; ls -d /data/root/.system-volume /data/root/private/var/.data-volume /data/root/sbin/launchd 2>&1; echo ---; du -sh /data/root 2>/dev/null; echo ---; ls /data/root/System/Library/Extensions 2>/dev/null | head -5' 2>&1
echo "=== G0_COMPUTE_DONE ==="