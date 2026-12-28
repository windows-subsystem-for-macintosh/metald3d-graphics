#!/bin/bash
# Stage the reims-vgpu tarball onto the NFS export for the MacBook (runs on dev WSL)
set -u
NFS_DIR="/home/kanoyami/spx_workspace/20inf_axion/work/hakios26_port/nfs_mac_build/wsm-gpu"
echo "=== FETCH TARBALLS ==="
scp -O -q HUAWEI@192.168.5.247:rvg-work.tgz HUAWEI@192.168.5.247:idroid-gpu-bundle.tgz /tmp/ || exit 1
ls -la /tmp/rvg-work.tgz /tmp/idroid-gpu-bundle.tgz
echo "=== EXTRACT TO NFS ==="
mkdir -p "$NFS_DIR"
tar -xzf /tmp/rvg-work.tgz -C "$NFS_DIR"
tar -xzf /tmp/idroid-gpu-bundle.tgz -C "$NFS_DIR"
echo "=== VERIFY ==="
ls "$NFS_DIR"
ls "$NFS_DIR/reims-vgpu/guest/bundle" | head -8
ls "$NFS_DIR/gpu/bundle" | head -5
du -sh "$NFS_DIR"
echo "=== STAGE_DONE ==="