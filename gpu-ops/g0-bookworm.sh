#!/bin/bash
# G0: bookworm container lavapipe check (the runtime image base) — runs in MateBook WSL
echo "=== BOOKWORM CONTAINER VULKAN CHECK ==="
docker run --rm --name wsm-vk-probe debian:bookworm-slim bash -c '
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq 2>&1 | tail -1
apt-get install -y -qq --no-install-recommends libvulkan1 mesa-vulkan-drivers vulkan-tools 2>&1 | tail -2
dpkg -l | grep -E "mesa-vulkan-drivers|libvulkan1" | cut -c2-60
ls /usr/share/vulkan/icd.d/ 2>&1
cat /usr/share/vulkan/icd.d/lvp_icd.json 2>/dev/null
vulkaninfo --summary 2>&1 | tail -20
' 2>&1 | tail -45
echo "=== BOOKWORM_COMPUTE ==="
# Reuse the host-compiled probe? No: recompile inside bookworm (glibc match).
docker run --rm --name wsm-vk-probe2 -v /mnt/c/Users/HUAWEI:/src:ro debian:bookworm-slim bash -c '
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq >/dev/null 2>&1
apt-get install -y -qq --no-install-recommends libvulkan1 mesa-vulkan-drivers glslang-tools >/dev/null 2>&1
gcc -std=c11 -O2 -o /tmp/probe /src/compute_probe.c -lvulkan 2>&1 | head -5
glslangValidator -V /src/compute.add.comp -o /tmp/add.spv 2>&1
if /tmp/probe /tmp/add.spv > /tmp/probe.out 2>&1; then rc=0; else rc=$?; fi
grep -vE "^step:" /tmp/probe.out
echo "BOOKWORM_PROBE_EXIT=$rc"
' 2>&1
echo "=== G0_BOOKWORM_DONE ==="
