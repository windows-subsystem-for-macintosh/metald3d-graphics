#!/bin/bash
# Extract the device-refusal reason (MateBook WSL)
echo "=== B-HARNESS.LOG (refusal context) ==="
timeout 20 docker exec wsm-gpu-builder bash -c 'grep -n -i -B2 -A6 "refus\|floor\|capabilit\|feature\|missing\|unsupported" /tmp/b-harness.log 2>/dev/null | head -50; echo ---; head -30 /tmp/b-harness.log 2>/dev/null' 2>&1
echo "=== B-HOST.LOG ==="
timeout 20 docker exec wsm-gpu-builder bash -c 'cat /tmp/b-host.log 2>/dev/null | head -30' 2>&1
echo "=== FLOOR.RS REQUIREMENTS ==="
sed -n '1,80p' /home/huawei/wsm/iDroid/work/src/metal2vulkan/crates/metal2vulkan-runtime/src/floor.rs 2>/dev/null
echo "=== DIAG4_DONE ==="