#!/bin/bash
# Tar the reims-vgpu working copy (no .git/target) on the MateBook (runs in MateBook WSL)
cd /home/huawei/wsm/iDroid || exit 1
echo "=== SIZES ==="
du -sh work/src/reims-vgpu work/src/reims-vgpu/.git 2>/dev/null
echo "=== TAR (exclude .git, target) ==="
tar -C work/src --exclude='reims-vgpu/.git' --exclude='reims-vgpu/target' -czf /mnt/c/Users/HUAWEI/rvg-work.tgz reims-vgpu
tar -C . --exclude='gpu/bundle/compat/.git' -czf /mnt/c/Users/HUAWEI/idroid-gpu-bundle.tgz gpu/bundle
ls -la /mnt/c/Users/HUAWEI/rvg-work.tgz /mnt/c/Users/HUAWEI/idroid-gpu-bundle.tgz
echo "=== TAR_DONE ==="