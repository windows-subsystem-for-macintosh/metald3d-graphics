#!/bin/bash
# G1 verification: artifacts, exports, ldd, harness, host handshake (MateBook WSL)
cd /home/huawei/wsm/iDroid || exit 1
GPU=build/gpu
echo "=== ARTIFACTS ==="
ls -la $GPU/dist/lib/libreims_vgpu.so $GPU/dist/bin/reims-vgpu-compile $GPU/dist/bin/harness \
      $GPU/host/bin/gpu-host $GPU/host/bin/gpu-link-probe $GPU/host/bin/record-device 2>&1
file $GPU/host/bin/gpu-host $GPU/dist/lib/libreims_vgpu.so 2>&1 | head -4
echo "=== EXPORTS ==="
echo "rvg_ T symbols: $(nm -D --defined-only $GPU/dist/lib/libreims_vgpu.so 2>/dev/null | grep -cE ' T rvg_')"
nm -D --defined-only $GPU/dist/lib/libreims_vgpu.so 2>/dev/null | grep -E 'rvg_android_set_native_window|rvg_graphics_device_create|rvg_graphics_device_region' | head -6
echo "=== LDD ==="
ldd $GPU/host/bin/gpu-host 2>&1 | head -8
echo "---"
ldd $GPU/dist/bin/harness 2>&1 | head -6
echo "=== G0.2: cargo metadata must resolve metal2vulkan to the patched working copy ==="
. "$HOME/.cargo/env" 2>/dev/null
(cd work/src/reims-vgpu && timeout 300 cargo metadata --format-version 1 --filter-platform aarch64-unknown-linux-gnu 2>/dev/null) | python3 -c '
import json, sys
m = json.load(sys.stdin)
ok = True
for p in m["packages"]:
    if p["name"].startswith("metal2vulkan"):
        good = p["manifest_path"].startswith("/home/huawei/wsm/iDroid/work/src/metal2vulkan/")
        print(("ok  " if good else "BAD ") + p["name"], p["version"], p["manifest_path"])
        ok = ok and good
print("G02_PATH_OK" if ok else "G02_PATH_FAIL")
'
echo "=== HARNESS (lavapipe, windowless device, every rvg_ function) ==="
export VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/lvp_icd.json
timeout 300 $GPU/dist/bin/harness > /tmp/harness.log 2>&1
echo "HARNESS_EXIT=$?"
tail -20 /tmp/harness.log
echo "=== GPU-HOST + PROBE (host handshake, two rounds) ==="
rm -f /tmp/wsm-gpu-test.sock
$GPU/host/bin/gpu-host -v --surface-ram 0 /tmp/wsm-gpu-test.sock > /tmp/gpu-host-test.log 2>&1 &
HPID=$!
sleep 3
timeout 150 $GPU/host/bin/gpu-link-probe /tmp/wsm-gpu-test.sock > /tmp/probe.log 2>&1
echo "PROBE_EXIT=$?"
tail -14 /tmp/probe.log
sleep 1
kill $HPID 2>/dev/null; wait $HPID 2>/dev/null
echo "=== HOST LOG TAIL ==="
tail -15 /tmp/gpu-host-test.log
echo "=== G1_VERIFY_DONE ==="