#!/bin/bash
# G0: install rustup + fetch patched GPU sources (runs in MateBook WSL)
export DEBIAN_FRONTEND=noninteractive
echo "=== RUSTUP ==="
if [ -x "$HOME/.cargo/bin/cargo" ]; then
  echo "already present: $("$HOME/.cargo/bin/cargo" --version 2>&1)"
else
  curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --default-toolchain none --profile minimal 2>&1 | tail -5
fi
. "$HOME/.cargo/env" 2>/dev/null
cargo --version 2>&1; rustc --version 2>&1
echo "=== GPU SOURCES (reims-vgpu + metal2vulkan) ==="
cd /home/huawei/wsm/iDroid || exit 1
scripts/gpu-sources.sh reims-vgpu metal2vulkan > /tmp/gpu-sources.log 2>&1
echo "SOURCES_EXIT=$?"
tail -25 /tmp/gpu-sources.log
echo "=== WORKTREE CHECK ==="
ls work/src/ 2>&1
for d in reims-vgpu metal2vulkan; do
  if [ -d "work/src/$d/.git" ]; then
    echo "-- $d HEAD: $(git -C "work/src/$d" rev-parse HEAD 2>&1)"
    git -C "work/src/$d" --no-pager log --oneline -2 2>&1
  fi
done
echo "=== TOOLCHAIN FILE ==="
cat work/src/reims-vgpu/rust-toolchain.toml 2>/dev/null || cat work/src/reims-vgpu/rust-toolchain 2>/dev/null || echo "(no rust-toolchain file)"
echo "=== CARGO [patch] SECTION (G0.2 check) ==="
grep -n -B2 -A8 'patch' work/src/reims-vgpu/Cargo.toml 2>/dev/null | head -40
echo "=== PINNED TOOLCHAIN TRIGGER ==="
if [ -d work/src/reims-vgpu ]; then
  (cd work/src/reims-vgpu && . "$HOME/.cargo/env" 2>/dev/null && timeout 500 cargo --version 2>&1 | tail -3)
fi
echo "=== G0_RUST_SOURCES_DONE ==="
