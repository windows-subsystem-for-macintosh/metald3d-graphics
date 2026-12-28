#!/bin/bash
# Build the GPU image and smoke-test it in-container (MateBook WSL)
cd /home/huawei/wsm/iDroid || exit 1
echo "=== BUILD IMAGE ==="
scripts/build-wsm-gpu-image.sh wsm-idroid:gpu-dev > /tmp/g1-image.log 2>&1
echo "IMAGE_BUILD_EXIT=$?"
tail -14 /tmp/g1-image.log
echo "=== SMOKE ==="
bash /mnt/c/Users/HUAWEI/g1-container-smoke.sh 2>&1 | tail -45
echo "=== IMAGE_SMOKE_DONE ==="