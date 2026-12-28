#!/bin/bash
# Diagnose the builder build-step failure (MateBook WSL)
echo "=== BUILDER LOG (build section) ==="
grep -n -A14 "=== BUILD" /home/huawei/wsm/logs/g1-builder.log 2>/dev/null | head -30
grep -n "BUILD_EXIT\|TOOLCHAIN\|CARGO\|error" /home/huawei/wsm/logs/g1-builder.log 2>/dev/null | head -15
echo "=== LOG MTIMES ==="
ls -la --time-style=full-iso /home/huawei/wsm/logs/ 2>/dev/null
ls -la --time-style=full-iso /home/huawei/wsm/iDroid/build/gpu/dist/lib/ /home/huawei/wsm/iDroid/build/gpu/host/bin/ 2>/dev/null
echo "=== START BUILDER CONTAINER ==="
docker start wsm-gpu-builder >/dev/null 2>&1 && echo started || echo start-failed
echo "=== CONTAINER INTERNALS ==="
timeout 30 docker exec wsm-gpu-builder bash -c '
echo "--- cargo env ---"; ls /root/.cargo/env /root/.cargo/bin/cargo 2>&1
echo "--- toolchains ---"; ls /root/.rustup/toolchains/ 2>&1
echo "--- b-build.log ---"; ls -la /tmp/b-build.log 2>&1; tail -25 /tmp/b-build.log 2>&1
echo "--- /work/build ---"; ls /work/build/ 2>&1
echo "--- nightly check ---"; cd /work/work/src/reims-vgpu 2>/dev/null && . /root/.cargo/env 2>/dev/null && timeout 60 cargo --version 2>&1 | tail -2
' 2>&1
echo "=== DIAG2_DONE ==="