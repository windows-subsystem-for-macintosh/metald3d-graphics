#!/bin/bash
# Wait for the .aar download, verify SHA-1, import the component, verify (MacBook)
echo "=== WAIT FOR DOWNLOAD ==="
for i in $(seq 1 30); do
  SZ=$(stat -f%z ~/metal-toolchain.aar 2>/dev/null || echo 0)
  if [ "$SZ" -ge 838860800 ]; then break; fi
  # also break if the curl process is gone and the size stopped growing
  if ! pgrep -f "metal-toolchain.aar" > /dev/null 2>&1; then
    sleep 3
    SZ2=$(stat -f%z ~/metal-toolchain.aar 2>/dev/null || echo 0)
    [ "$SZ2" = "$SZ" ] && break
  fi
  sleep 10
done
SZ=$(stat -f%z ~/metal-toolchain.aar 2>/dev/null || echo 0)
echo "size=$SZ (want 838860800)"
cat ~/metal-dl3.log 2>/dev/null | head -3
echo "=== SHA-1 VERIFY ==="
GOT=$(openssl dgst -sha1 -binary ~/metal-toolchain.aar 2>/dev/null | base64)
echo "got:      $GOT"
echo "expected: exNeGJ0SfdIdiZq6LsvMSGqlozA="
[ "$GOT" = "exNeGJ0SfdIdiZq6LsvMSGqlozA=" ] && echo SHA_OK || echo SHA_MISMATCH
echo "=== IMPORT ==="
xcodebuild -importComponent metaltoolchain -importPath ~/metal-toolchain.aar 2>&1 | head -8
echo "=== VERIFY ==="
xcodebuild -showComponent MetalToolchain -json 2>&1 | head -5
xcrun -sdk macosx metal --version 2>&1 | head -3
echo "=== IMPORT_DONE ==="