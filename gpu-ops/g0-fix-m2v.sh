#!/bin/bash
# Fix metal2vulkan working copy, trigger pinned toolchain, verify cargo metadata (MateBook WSL)
cd /home/huawei/wsm/iDroid || exit 1
echo "=== M2V DIR STATE ==="
ls -A work/src/metal2vulkan 2>&1 | head -5
echo "commits: $(git -C work/src/metal2vulkan rev-list --count HEAD 2>/dev/null || echo 0)"
echo "=== REMOVE INCOMPLETE COPY ==="
rm -rf work/src/metal2vulkan
echo "=== GPU SOURCES metal2vulkan ==="
scripts/gpu-sources.sh metal2vulkan > /tmp/gpu-sources-m2v.log 2>&1
echo "M2V_SOURCES_EXIT=$?"
cat /tmp/gpu-sources-m2v.log
echo "=== M2V STATE ==="
git -C work/src/metal2vulkan rev-parse HEAD 2>&1
git -C work/src/metal2vulkan branch --show-current 2>&1
git -C work/src/metal2vulkan --no-pager log --oneline -2 2>&1
echo "=== TOOLCHAIN TRIGGER (nightly-2026-11-03) ==="
cd work/src/reims-vgpu || exit 1
. "$HOME/.cargo/env" 2>/dev/null
timeout 900 cargo --version 2>&1 | tail -5
echo "=== CARGO METADATA (G0.2 verify: metal2vulkan must resolve to ../metal2vulkan) ==="
timeout 600 cargo metadata --format-version 1 --filter-platform aarch64-unknown-linux-gnu 2>/tmp/metadata.err | python3 -c '
import json, sys
try:
    m = json.load(sys.stdin)
except Exception as e:
    print("metadata parse failed:", e)
    sys.exit(1)
found = 0
for p in m["packages"]:
    if p["name"].startswith("metal2vulkan"):
        found += 1
        print(p["name"], p["version"], p["manifest_path"])
print("metal2vulkan packages:", found)
'
tail -5 /tmp/metadata.err 2>/dev/null
echo "=== G0_FIX_M2V_DONE ==="