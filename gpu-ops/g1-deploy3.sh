#!/bin/bash
# Deploy the headless/clang fixes, commit, restart the build (MateBook WSL)
cd /home/huawei/wsm/iDroid || exit 1
cp /mnt/c/Users/HUAWEI/display_headless.hpp gpu/host/display_headless.hpp
cp /mnt/c/Users/HUAWEI/build-gpu-linux.sh scripts/build-gpu-linux.sh
chmod +x scripts/build-gpu-linux.sh
echo "=== GIT STATUS ==="
git status --porcelain
git add gpu/host/display_headless.hpp scripts/build-gpu-linux.sh
git -c user.name="WSM agent" -c user.email="wsm@local" commit -s -m "wsm: headless display_link include; clang++ for the Linux host build

- display_headless.hpp takes kernel/display_link.h in, which display_out.hpp
  carries in on Android: display_clamp_period_ns and the link's types are
  present() scope on every build.
- build-gpu-linux.sh takes clang++ for gpu-host.cpp: its (void) casts suppress
  warn_unused_result for clang, not for gcc, and the Android build takes the
  NDK's clang too." 2>&1 | tail -2
git --no-pager log --oneline -4
echo "=== RESTART BUILD ==="
cd /home/huawei/wsm
: > logs/g1-build.log
nohup bash /mnt/c/Users/HUAWEI/g1-build.sh > /home/huawei/wsm/logs/g1-build.log 2>&1 &
echo "G1_BUILD_PID=$!"
sleep 5
tail -3 logs/g1-build.log
echo DEPLOY3_DONE