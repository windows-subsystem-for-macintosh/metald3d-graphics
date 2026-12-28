#!/bin/bash
# Deploy the noble-based Dockerfile, commit, rebuild the image, smoke (MateBook WSL)
cd /home/huawei/wsm/iDroid || exit 1
cp /mnt/c/Users/HUAWEI/Dockerfile.wsm-gpu docker/Dockerfile.wsm-gpu
echo "=== GIT STATUS ==="
git status --porcelain
git add docker/Dockerfile.wsm-gpu
git -c user.name="WSM agent" -c user.email="wsm@local" commit -s -m "wsm: GPU image on Ubuntu 24.04 — bookworm's Mesa 22.3 is below the floor

bookworm's mesa-vulkan-drivers 22.3.6 Lavapipe is below metal2vulkan's floor:
it lacks the descriptor-indexing features (runtimeDescriptorArray, the
partially-bound and update-after-bind bindings, the non-uniform and dynamic
indexing features) and the update-after-bind limits (65536 against the 196608
and 393224 the runtime requires); the refusal is the device's first of its
kind. Ubuntu 24.04's Mesa 25.2 is the version the host's harness and the
GPU link's handshake passed. ikernel and fwprep come from the bookworm image
and run on 24.04's newer glibc, forward compatible." 2>&1 | tail -2
git --no-pager log --oneline -4
echo "=== REBUILD IMAGE ==="
scripts/build-wsm-gpu-image.sh wsm-idroid:gpu-dev > /tmp/g1-image2.log 2>&1
echo "IMAGE_BUILD_EXIT=$?"
tail -8 /tmp/g1-image2.log
echo "=== SMOKE ==="
bash /mnt/c/Users/HUAWEI/g1-container-smoke.sh 2>&1 | tail -40
echo "=== NOBLE_SMOKE_DONE ==="