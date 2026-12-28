#!/bin/bash
# Install the bundle into the macOS rootfs volume (MateBook WSL)
set -eu
echo "=== NFS MOUNT CHECK ==="
if ! mountpoint -q /mnt/spx-nfs 2>/dev/null; then
  echo "remounting..."
  sudo mount -t nfs -o vers=3 192.168.5.102:/home/kanoyami/spx_workspace/20inf_axion/work/hakios26_port/nfs_mac_build /mnt/spx-nfs 2>&1 || true
fi
mount | grep spx-nfs | head -2
ls /mnt/spx-nfs/wsm-gpu/bundle-mac/reims-graphics.bundle/Contents/ 2>&1
echo "=== INSTALL INTO VOLUME ==="
for i in $(seq 1 30); do docker info >/dev/null 2>&1 && break; sleep 2; done
docker run --rm -v wsm-macos-data:/data -v /mnt/spx-nfs:/nfs:ro alpine sh -c '
set -e
EXT=/data/root/System/Library/Extensions
if [ -e "$EXT/reims-graphics.bundle" ]; then
  echo "existing bundle found - backing up"
  rm -rf "$EXT/reims-graphics.bundle.prev"
  mv "$EXT/reims-graphics.bundle" "$EXT/reims-graphics.bundle.prev"
fi
cp -R /nfs/wsm-gpu/bundle-mac/reims-graphics.bundle "$EXT/"
echo "--- installed ---"
ls "$EXT/reims-graphics.bundle/Contents/"
ls "$EXT/reims-graphics.bundle/Contents/Resources/"
ls -la "$EXT/reims-graphics.bundle/Contents/MacOS/"
' 2>&1
echo "=== INSTALL_DONE ==="