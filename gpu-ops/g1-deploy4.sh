#!/bin/bash
# Commit the probe/build fixes and launch the bookworm builder (MateBook WSL)
cd /home/huawei/wsm/iDroid || exit 1
cp /mnt/c/Users/HUAWEI/gpu-link-probe.cpp gpu/tests/gpu-link-probe.cpp
cp /mnt/c/Users/HUAWEI/build-gpu-linux.sh scripts/build-gpu-linux.sh
chmod +x scripts/build-gpu-linux.sh gpu/tests/gpu-link-probe.cpp
echo "=== GIT STATUS ==="
git status --porcelain
git add gpu/tests/gpu-link-probe.cpp scripts/build-gpu-linux.sh
git -c user.name="WSM agent" -c user.email="wsm@local" commit -s -m "wsm: probe exit code; CARGO_TARGET_DIR support in build-gpu-linux.sh

- gpu-link-probe.cpp: fail() returns 1, so a failed check exits non-zero (it
  returned false, and main turned that into 0).
- build-gpu-linux.sh: takes the artifacts from CARGO_TARGET_DIR when set, so
  the bookworm builder container builds beside the host build's target
  directory." 2>&1 | tail -2
git --no-pager log --oneline -4
echo "=== LAUNCH BUILDER ==="
cd /home/huawei/wsm
: > logs/g1-builder.log
setsid nohup bash /mnt/c/Users/HUAWEI/g1-builder.sh > /home/huawei/wsm/logs/g1-builder.log 2>&1 &
echo "BUILDER_PID=$!"
sleep 4
head -3 logs/g1-builder.log 2>&1
echo COMMIT_AND_LAUNCH_DONE