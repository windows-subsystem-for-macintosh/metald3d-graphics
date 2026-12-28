#!/bin/bash
# Deploy the GPU image files to the worktree and commit (MateBook WSL)
cd /home/huawei/wsm/iDroid || exit 1
cp /mnt/c/Users/HUAWEI/wsm-gpu-entrypoint.sh docker/wsm-gpu-entrypoint.sh
cp /mnt/c/Users/HUAWEI/Dockerfile.wsm-gpu docker/Dockerfile.wsm-gpu
cp /mnt/c/Users/HUAWEI/build-wsm-gpu-image.sh scripts/build-wsm-gpu-image.sh
chmod +x docker/wsm-gpu-entrypoint.sh scripts/build-wsm-gpu-image.sh
bash -n docker/wsm-gpu-entrypoint.sh && echo entrypoint-syntax-ok
bash -n scripts/build-wsm-gpu-image.sh && echo image-script-syntax-ok
git status --porcelain
git add docker/wsm-gpu-entrypoint.sh docker/Dockerfile.wsm-gpu scripts/build-wsm-gpu-image.sh
git -c user.name="WSM agent" -c user.email="wsm@local" commit -s -m "wsm: GPU image — wsm-gpu-entrypoint.sh supervising gpu-host and ikernel

- docker/wsm-gpu-entrypoint.sh: the macOS-profile launcher plus the GPU host;
  the kHello/kOpen handshake (gpu-link-probe) gates ikernel's --gpu under a
  finite timeout; WSM_GPU=off|lavapipe|vulkan; /data/mac-panel refreshes the
  rootfs display override only when the geometry changes.
- docker/Dockerfile.wsm-gpu: the wsm-idroid:mac-dev base plus the GPU parts
  built by scripts/build-gpu-linux.sh and the distro's Mesa (Lavapipe).
- scripts/build-wsm-gpu-image.sh: stages the image context (the repo's
  .dockerignore excludes build/) and builds it." 2>&1 | tail -2
git --no-pager log --oneline -3
echo "=== DEPLOY2_DONE ==="