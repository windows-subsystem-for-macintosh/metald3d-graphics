#!/bin/bash
# Check the rootfs volume: existing bundle, wire version, registry refs (MateBook WSL)
for i in $(seq 1 30); do docker info >/dev/null 2>&1 && break; sleep 2; done
echo "=== EXISTING BUNDLE IN VOLUME ==="
docker run --rm -v wsm-macos-data:/data alpine sh -c '
ls /data/root/System/Library/Extensions/ 2>/dev/null | grep -i -E "rgfx|reims|graphics" || echo "(no rgfx/reims bundle)"
echo "--- kext count ---"; ls /data/root/System/Library/Extensions/ 2>/dev/null | wc -l
echo "--- ProductVersion ---"; grep -A1 ProductVersion /data/root/System/Library/CoreServices/SystemVersion.plist 2>/dev/null | head -4
' 2>&1
echo "=== RGFX_VERSION ==="
grep -n "define RGFX_VERSION" /home/huawei/wsm/iDroid/work/src/reims-vgpu/crates/reims-vgpu-graphics/include/reims_graphics_wire.h 2>/dev/null
echo "=== REGISTRY ACCELERATOR REFS ==="
grep -rn "RgfxAccelerator" /home/huawei/wsm/iDroid/tools/fwprep/*.go 2>/dev/null | head -6
grep -rn "reims-graphics" /home/huawei/wsm/iDroid/tools/fwprep/*.go 2>/dev/null | head -6
echo "=== VOLCHECK_DONE ==="