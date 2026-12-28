#!/bin/bash
# G2: build the macOS guest bundle on the MacBook (reims-graphics.bundle, arm64e+arm64)
# Run on the MacBook (bytedance@192.168.5.225). The tree is staged on the dev
# machine's NFS export (…/nfs_mac_build/wsm-gpu), mounted here at ~/hakios26_nfs.
set -euo pipefail
NFS=$HOME/hakios26_nfs/wsm-gpu
WORK=$HOME/wsm-gpu-build
[ -d "$NFS/reims-vgpu" ] || { echo "staged tree missing at $NFS"; exit 1; }
mkdir -p "$WORK"
if [ ! -d "$WORK/reims-vgpu" ]; then
  echo "=== COPY TREE LOCALLY (NFS make is slow) ==="
  cp -R "$NFS/reims-vgpu" "$WORK/"
  mkdir -p "$WORK/gpu"
  cp -R "$NFS/gpu/bundle" "$WORK/gpu/"
fi
cd "$WORK/reims-vgpu/guest/bundle"
echo "=== BUILD PACKAGE (arm64e + arm64, ad-hoc signed) ==="
make -j8 BUILD="$WORK/build" PACKAGE_ARCHS="arm64e arm64" package
echo "=== RESULT ==="
ls -la "$WORK/build/package/" 2>&1
find "$WORK/build/package/reims-graphics.bundle" -maxdepth 3 2>/dev/null | head -12
codesign -dv "$WORK/build/package/reims-graphics.bundle" 2>&1 | head -4
lipo -info "$WORK/build/package/reims-graphics.bundle/Contents/MacOS/reims-graphics" 2>&1
echo "=== MAC_BUNDLE_DONE ==="