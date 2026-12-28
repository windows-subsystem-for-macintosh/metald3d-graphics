#!/bin/bash
# G0: bookworm compute probe with build deps (runs in MateBook WSL)
echo "=== BOOKWORM_COMPUTE_V2 ==="
docker run --rm --name wsm-vk-probe3 -v /mnt/c/Users/HUAWEI:/src:ro debian:bookworm-slim bash -c '
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq >/dev/null 2>&1
apt-get install -y -qq --no-install-recommends libvulkan1 mesa-vulkan-drivers glslang-tools build-essential libvulkan-dev >/dev/null 2>&1
echo "apt-done"
gcc -std=c11 -O2 -o /tmp/probe /src/compute_probe.c -lvulkan 2>&1 | head -5
echo "gcc-rc=$?"
glslangValidator -V /src/compute.add.comp -o /tmp/add.spv 2>&1 | head -3
echo "spv-rc=$?"
if /tmp/probe /tmp/add.spv > /tmp/probe.out 2>&1; then rc=0; else rc=$?; fi
grep -vE "^step:" /tmp/probe.out
echo "BOOKWORM_PROBE_EXIT=$rc"
dpkg -l | grep -E "mesa-vulkan-drivers" | cut -c2-60
' 2>&1
echo "=== G0_BOOKWORM2_DONE ==="