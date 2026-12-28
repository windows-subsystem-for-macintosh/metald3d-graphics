#!/bin/bash
# Diagnose wsm-mac-g3 exit, remount NFS, check the new GPU environment (MateBook WSL)
echo "=== wsm-mac-g3 LOGS ==="
for i in $(seq 1 30); do docker info >/dev/null 2>&1 && break; sleep 2; done
docker logs --tail 30 wsm-mac-g3 2>&1 | head -35
echo "=== REMOUNT NFS ==="
if ! mountpoint -q /mnt/spx-nfs 2>/dev/null; then
  sudo mount -t nfs -o vers=3,nolock 192.168.5.102:/home/kanoyami/spx_workspace/20inf_axion/work/hakios26_port/nfs_mac_build /mnt/spx-nfs 2>&1 | head -2
fi
mount | grep spx-nfs | head -1 || echo "(nfs still not mounted)"
echo "=== VULKAN ENVIRONMENT NOW ==="
ls /usr/share/vulkan/icd.d/ 2>/dev/null | head -12
ls /usr/lib/aarch64-linux-gnu/libvulkan*.so* 2>/dev/null | head -5
echo "=== DXG CHECK ==="
ls -l /dev/dxg 2>&1
echo "=== DIAG14_DONE ==="