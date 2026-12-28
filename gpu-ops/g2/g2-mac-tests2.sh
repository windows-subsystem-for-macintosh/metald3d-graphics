#!/bin/bash
# G2 test build, source-mode (runs on the MacBook).
# No Metal Toolchain needed: shaders ship as raw MSL in __TEXT,__mslsrc; the tests
# compile them at run time (Apple JIT on the Mac, metal2vulkan inside the guest).
set -euo pipefail
NFS=$HOME/hakios26_nfs/wsm-gpu
WORK=$HOME/wsm-gpu-build
mkdir -p "$WORK/tests"
cp "$NFS/tests-guest/metaldev.m" "$NFS/tests-guest/metaltri.m" \
   "$NFS/tests-guest/metalsurf.m" "$NFS/tests-guest/metalfetch.m" \
   "$NFS/tests-guest/metaltri.metal" "$WORK/tests/"
cd "$WORK"
echo "=== TESTS (macOS SDK, arm64e) ==="
for t in metaldev metaltri metalsurf metalfetch; do
  case $t in
    metaldev) extra="-framework Metal" ;;
    *) extra="-Wl,-sectcreate,__TEXT,__mslsrc,tests/metaltri.metal -lsqlite3" ;;
  esac
  # shellcheck disable=SC2086
  xcrun -sdk macosx clang -arch arm64e -mmacosx-version-min=26.0 -O1 -g -fobjc-arc \
    -framework Foundation -framework IOKit -framework Metal -framework IOSurface $extra tests/$t.m -o $t
  codesign -f -s - $t
  echo "built $t"
done
echo "=== NATIVE REFERENCE RUNS (real Metal on this Mac) ==="
./metaldev  > ref-metaldev.txt  2>&1; echo "metaldev exit=$?";  tail -4 ref-metaldev.txt
./metaltri  > ref-metaltri.txt  2>&1; echo "metaltri exit=$?";  tail -8 ref-metaltri.txt
./metalsurf > ref-metalsurf.txt 2>&1; echo "metalsurf exit=$?"; tail -6 ref-metalsurf.txt
./metalfetch > ref-metalfetch.txt 2>&1; echo "metalfetch exit=$?"; tail -6 ref-metalfetch.txt
ls -la ref-*.txt metaldev metaltri metalsurf metalfetch 2>/dev/null | head -10
echo "=== MAC_TESTS2_DONE ==="
