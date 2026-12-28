#!/bin/bash
# Inspect the SDL/window dependency gating in the reims-vgpu working copy (MateBook WSL)
RVG=/home/huawei/wsm/iDroid/work/src/reims-vgpu
echo "=== WINDOW CRATE CARGO ==="
cat "$RVG/crates/reims-vgpu-window/Cargo.toml" 2>&1 | head -50
echo "=== SDL3-SYS DEP REFERENCES ==="
grep -rn "sdl3" "$RVG/crates" --include=Cargo.toml 2>/dev/null | head -10
grep -rn "sdl3\|SDL" "$RVG/crates/reims-vgpu-window/src" 2>/dev/null | head -10
echo "=== WHO DEPENDS ON WINDOW ==="
grep -rn "reims-vgpu-window" "$RVG/crates" --include=Cargo.toml 2>/dev/null | head -10
echo "=== WINDOW SRC FILES ==="
ls "$RVG/crates/reims-vgpu-window/src" 2>&1
echo "=== INSPECT_DONE ==="