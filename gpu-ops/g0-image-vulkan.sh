#!/bin/bash
# G0: base image layout probe + WSL host Vulkan/lavapipe probe (runs in MateBook WSL)
echo "=== IMAGE LAYOUT (wsm-ios) ==="
for i in $(seq 1 30); do docker info >/dev/null 2>&1 && break; sleep 2; done
docker exec wsm-ios sh -c 'ls /usr/local/bin/; echo ---OPT; ls /opt/idroid/ /opt/idroid/docker/ 2>&1; echo ---OSREL; head -2 /etc/os-release; echo ---DATA; ls /data/ 2>&1' 2>&1
echo "=== WSM-MAC STATE ==="
docker inspect wsm-mac --format 'status={{.State.Status}} env={{json .Config.Env}} binds={{json .HostConfig.Binds}} ports={{json .HostConfig.PortBindings}} restart={{json .HostConfig.RestartPolicy}}' 2>&1 | head -3
docker ps -a --filter name=wsm-mac --format '{{.Names}} | {{.Status}}' 2>&1
echo "=== APT INSTALL VULKAN STACK ==="
export DEBIAN_FRONTEND=noninteractive
sudo apt-get update -qq 2>&1 | tail -2
sudo apt-get install -y -qq --no-install-recommends libvulkan1 mesa-vulkan-drivers vulkan-tools glslang-tools 2>&1 | tail -4
echo "=== INSTALLED VERSIONS ==="
dpkg -l 2>/dev/null | grep -E 'mesa-vulkan-drivers|libvulkan1 |vulkan-tools|glslang-tools' | awk '{print $2, $3}'
echo "=== ICD FILES ==="
ls /usr/share/vulkan/icd.d/ /etc/vulkan/icd.d/ 2>&1
for f in /usr/share/vulkan/icd.d/*.json; do [ -f "$f" ] && { echo "-- $f"; cat "$f"; }; done 2>/dev/null
echo "=== VULKANINFO SUMMARY ==="
vulkaninfo --summary 2>&1 | head -45
echo "=== G0_IMAGE_VULKAN_DONE ==="