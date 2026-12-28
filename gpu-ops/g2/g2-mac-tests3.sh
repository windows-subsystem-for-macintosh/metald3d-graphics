#!/bin/bash
# G2 test build, precompiled-metallib mode (runs on the MacBook).
# No Metal Toolchain needed: metallibc compiles metaltri.metal with the runtime compiler
# (libraryDataContents answers the .metallib bytes of AIR); the tests embed it in
# __DATA,__metallib and load with newLibraryWithData: — the iDroid scripts/build-guest.sh
# model, with no shader compiler in the guest.
set -euo pipefail
NFS=$HOME/hakios26_nfs/wsm-gpu
WORK=$HOME/wsm-gpu-build
mkdir -p "$WORK/tests"
cp "$NFS/tests-guest/metaldev.m" "$NFS/tests-guest/metaltri.m" \
   "$NFS/tests-guest/metalsurf.m" "$NFS/tests-guest/metalfetch.m" \
   "$NFS/tests-guest/metaltri.metal" "$NFS/tests-guest/metallibc.m" "$WORK/tests/"
cd "$WORK"
echo "=== metallibc build + run (runtime compiler -> .metallib) ==="
xcrun -sdk macosx clang -arch arm64 -mmacosx-version-min=26.0 -O1 -fobjc-arc \
  -framework Foundation -framework Metal tests/metallibc.m -o metallibc
codesign -f -s - metallibc
./metallibc tests/metaltri.metal metaltri.metallib
ls -la metaltri.metallib
head -c 64 metaltri.metallib | xxd
echo "=== TESTS (macOS SDK, arm64e, embedded metallib) ==="
for t in metaldev metaltri metalsurf metalfetch; do
  case $t in
    metaldev) extra="-framework Metal" ;;
    *) extra="-Wl,-sectcreate,__DATA,__metallib,metaltri.metallib -lsqlite3" ;;
  esac
  # shellcheck disable=SC2086
  xcrun -sdk macosx clang -arch arm64e -mmacosx-version-min=26.0 -O1 -g -fobjc-arc \
    -framework Foundation -framework IOKit -framework Metal -framework IOSurface $extra tests/$t.m -o $t
  codesign -f -s - $t
  echo "built $t"
done
echo "=== NATIVE REFERENCE RUNS (real Metal on this Mac, data path) ==="
./metaldev   > ref-metaldev.txt   2>&1; echo "metaldev exit=$?";   tail -4 ref-metaldev.txt
./metaltri   > ref-metaltri.txt   2>&1; echo "metaltri exit=$?";   tail -8 ref-metaltri.txt
./metalsurf  > ref-metalsurf.txt  2>&1; echo "metalsurf exit=$?";  tail -6 ref-metalsurf.txt
./metalfetch > ref-metalfetch.txt 2>&1; echo "metalfetch exit=$?"; tail -6 ref-metalfetch.txt
echo "=== STAGE TO NFS g2-binaries ==="
mkdir -p "$NFS/tests-guest/g2-binaries"
cp metaldev metaltri metalsurf metalfetch metaltri.metallib metallibc "$NFS/tests-guest/g2-binaries/"
cp ref-metaldev.txt ref-metaltri.txt ref-metalsurf.txt ref-metalfetch.txt "$NFS/tests-guest/g2-binaries/"
ls -la "$NFS/tests-guest/g2-binaries/" | head -20
echo "=== MAC_TESTS3_DONE ==="
