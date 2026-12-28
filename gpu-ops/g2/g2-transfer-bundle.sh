#!/bin/bash
# Transfer the bundle: MacBook -> dev machine -> NFS export (dev WSL)
set -eu
NFS=/home/kanoyami/spx_workspace/20inf_axion/work/hakios26_port/nfs_mac_build/wsm-gpu
echo "=== TAR ON MACBOOK ==="
ssh -o ConnectTimeout=12 bytedance@192.168.5.225 "cd ~/wsm-gpu-build/build/package && tar -czf ~/reims-graphics.bundle.tgz reims-graphics.bundle && ls -la ~/reims-graphics.bundle.tgz"
echo "=== FETCH TO DEV ==="
scp -O -q bytedance@192.168.5.225:reims-graphics.bundle.tgz /tmp/
echo "=== EXTRACT TO NFS ==="
mkdir -p "$NFS/bundle-mac"
rm -rf "$NFS/bundle-mac/reims-graphics.bundle"
tar -xzf /tmp/reims-graphics.bundle.tgz -C "$NFS/bundle-mac"
ls "$NFS/bundle-mac/reims-graphics.bundle/Contents/"
echo "=== TRANSFER_DONE ==="