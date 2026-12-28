#!/bin/bash
# Install the bundle into the macOS rootfs volume, via /mnt/c (MateBook WSL)
set -eu
echo "=== FIX NFS MOUNT (best effort, for later use) ==="
if ! mountpoint -q /mnt/spx-nfs 2>/dev/null; then
  sudo mount -t nfs -o vers=3,nolock 192.168.5.102:/home/kanoyami/spx_workspace/20inf_axion/work/hakios26_port/nfs_mac_build /mnt/spx-nfs 2>&1 || true
fi
mount | grep spx-nfs | head -1 || echo "(nfs not mounted)"
echo "=== INSTALL INTO VOLUME (via /mnt/c) ==="
ls -la /mnt/c/Users/HUAWEI/reims-graphics.bundle.tgz 2>&1
for i in $(seq 1 30); do docker info >/dev/null 2>&1 && break; sleep 2; done
docker run --rm -v wsm-macos-data:/data -v /mnt/c/Users/HUAWEI:/src:ro alpine sh -c '
set -e
EXT=/data/root/System/Library/Extensions
if [ -e "$EXT/reims-graphics.bundle" ]; then
  echo "existing bundle found - backing up"
  rm -rf "$EXT/reims-graphics.bundle.prev"
  mv "$EXT/reims-graphics.bundle" "$EXT/reims-graphics.bundle.prev"
fi
cd /tmp
tar -xzf /src/reims-graphics.bundle.tgz
cp -R /tmp/reims-graphics.bundle "$EXT/"
echo "--- installed ---"
ls "$EXT/reims-graphics.bundle/Contents/"
ls "$EXT/reims-graphics.bundle/Contents/Resources/"
ls -la "$EXT/reims-graphics.bundle/Contents/MacOS/"
head -c 4 "$EXT/reims-graphics.bundle/Contents/MacOS/reims-graphics" | od -An -tx1 | head -1
' 2>&1
echo "=== INSTALL2_DONE ==="