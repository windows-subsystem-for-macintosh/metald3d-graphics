#!/bin/bash
# G2: build the turn library with metallibc (no Metal toolchain) and rebuild the
# reims-graphics bundle with RGFX_EMBED_TURN. Runs on the MacBook.
# The rotation test of metalsurf needs the bundle's turn shader; a standalone guest
# has no launchd to start MTLCompilerService, so the .metallib bytes go in the binary.
set -euo pipefail
NFS=$HOME/hakios26_nfs/wsm-gpu
WORK=$HOME/wsm-gpu-build
SRC=$WORK/reims-vgpu/guest/bundle
[ -d "$SRC" ] || { echo "tree missing at $SRC"; exit 1; }

echo "=== metallibc (if missing) ==="
if [ ! -x "$WORK/metallibc" ]; then
  xcrun -sdk macosx clang -arch arm64 -mmacosx-version-min=26.0 -O1 -fobjc-arc \
    -framework Foundation -framework Metal "$NFS/tests-guest/metallibc.m" -o "$WORK/metallibc"
  codesign -f -s - "$WORK/metallibc"
fi

echo "=== SYNC CHANGED SOURCES FROM NFS ==="
cp "$NFS/reims-vgpu/guest/bundle/Makefile" "$SRC/Makefile"
cp "$NFS/reims-vgpu/guest/bundle/src/RgfxRotatedSurface.mm" "$SRC/src/RgfxRotatedSurface.mm"
cp "$NFS/reims-vgpu/guest/bundle/src/RgfxMetalDevice.mm" "$SRC/src/RgfxMetalDevice.mm"

echo "=== EXTRACT TURN SOURCE ==="
sed -n '/^static NSString .*kRgfxRotateSource = @R"(/,/^)";/ { /^static NSString /d; /^)";/d; p; }' \
    "$SRC/src/RgfxRotatedSurface.mm" > "$WORK/turn.metal"
wc -l "$WORK/turn.metal"
head -4 "$WORK/turn.metal"
tail -2 "$WORK/turn.metal"

echo "=== COMPILE TURN (metallibc, the runtime compiler) ==="
"$WORK/metallibc" "$WORK/turn.metal" "$WORK/turn.metallib"
head -c 32 "$WORK/turn.metallib" | xxd

echo "=== RgfxTurn.inc into the tree ==="
xxd -i -n rgfxTurn "$WORK/turn.metallib" | sed 's/^unsigned/static const unsigned/; /rgfxTurn_len/d' > "$SRC/src/RgfxTurn.inc"
head -2 "$SRC/src/RgfxTurn.inc"
wc -c "$SRC/src/RgfxTurn.inc"

echo "=== REBUILD BUNDLE (clean, arm64e + arm64) ==="
rm -rf "$WORK/build"
cd "$SRC"
make -j8 BUILD="$WORK/build" PACKAGE_ARCHS="arm64e arm64" package
ls -la "$WORK/build/package/"
lipo -info "$WORK/build/package/reims-graphics.bundle/Contents/MacOS/reims-graphics"
codesign -dv "$WORK/build/package/reims-graphics.bundle" 2>&1 | head -4

echo "=== TGZ FOR DEPLOY ==="
cd "$WORK/build/package"
tar czf "$WORK/reims-graphics3.tgz" reims-graphics.bundle
ls -la "$WORK/reims-graphics3.tgz"
md5 -q "$WORK/reims-graphics3.tgz" || md5sum "$WORK/reims-graphics3.tgz"
echo "=== MAC_BUNDLE2_DONE ==="
