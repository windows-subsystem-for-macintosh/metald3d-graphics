#!/bin/bash
# Verify the built bundle and launch the test-program build (runs on the MacBook)
set -u
B=$HOME/wsm-gpu-build/build/package/reims-graphics.bundle
echo "=== BUNDLE STRUCTURE ==="
find "$B" -maxdepth 3 2>/dev/null | head -12
echo "=== WIRES VERSION MARKER ==="
ls "$B/Contents/Resources/" 2>/dev/null
echo "=== SIGNATURE ==="
codesign -dv "$B" 2>&1 | head -5
echo "=== EXECUTABLE ==="
lipo -info "$B/Contents/MacOS/reims-graphics" 2>&1
file "$B/Contents/MacOS/reims-graphics" 2>&1 | head -2
echo "=== INFO.PLIST (head) ==="
plutil -p "$B/Contents/Info.plist" 2>/dev/null | head -12
echo "=== LAUNCH TEST BUILD ==="
nohup bash ~/g2-mac-tests.sh > ~/wsm-gpu-tests.log 2>&1 &
echo "TESTS_PID=$!"
echo "=== VERIFY_DONE ==="