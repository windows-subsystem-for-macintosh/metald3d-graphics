#!/bin/bash
# Build the G2 test programs against the macOS SDK + native reference runs (MacBook)
set -euo pipefail
NFS=$HOME/hakios26_nfs/wsm-gpu
WORK=$HOME/wsm-gpu-build
mkdir -p "$WORK/tests" "$WORK/shaders"
cp "$NFS/tests-guest/metaldev.m" "$NFS/tests-guest/metaltri.m" "$NFS/tests-guest/metaltri.metal" \
   "$NFS/tests-guest/metalsurf.m" "$NFS/tests-guest/metalfetch.m" "$WORK/tests/"
cd "$WORK"
echo "=== SHADER (macOS SDK) ==="
xcrun -sdk macosx metal -mmacosx-version-min=26.0 -c tests/metaltri.metal -o shaders/metaltri.air
xcrun -sdk macosx metallib shaders/metaltri.air -o shaders/metaltri.metallib
metal_flags="-framework Metal -framework IOSurface -Wl,-sectcreate,__DATA,__metallib,shaders/metaltri.metallib"
echo "=== TESTS ==="
for t in metaldev metaltri metalsurf metalfetch; do
  case $t in
    metaldev) extra="-framework Metal" ;;
    *) extra="$metal_flags -lsqlite3" ;;
  esac
  # shellcheck disable=SC2086
  xcrun -sdk macosx clang -arch arm64e -mmacosx-version-min=26.0 -O1 -g -fobjc-arc \
    -framework Foundation -framework IOKit $extra tests/$t.m -o $t
  codesign -f -s - $t
  echo "built $t"
done
echo "=== NATIVE REFERENCE RUNS (real Metal on this Mac) ==="
./metaldev > ref-metaldev.txt 2>&1; echo "metaldev exit=$?"
tail -6 ref-metaldev.txt
./metaltri > ref-metaltri.txt 2>&1; echo "metaltri exit=$?"
tail -8 ref-metaltri.txt
echo "=== MAC_TESTS_DONE ==="