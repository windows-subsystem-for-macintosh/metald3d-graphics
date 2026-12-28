#!/bin/bash
# Investigate the Metal Toolchain component state (runs on the MacBook)
echo "=== XCODE SELECT ==="
xcode-select -p
echo "=== TOOLCHAIN DIRS ==="
ls /Applications/Xcode.app/Contents/Developer/Toolchains/ 2>/dev/null
ls /Library/Developer/Toolchains/ 2>/dev/null || echo "(no /Library/Developer/Toolchains)"
echo "=== METAL BINARIES ==="
find /Applications/Xcode.app/Contents/Developer/Toolchains -maxdepth 4 -name "metal" -type f 2>/dev/null | head -3
find /Library/Developer -maxdepth 5 -name "metal" -type f 2>/dev/null | head -3
echo "=== XCRUN FIND ==="
xcrun --find metal 2>&1 | head -2
xcrun --sdk macosx --find metal 2>&1 | head -2
echo "=== XCRESULT DETAILS (last bundle) ==="
RB=$(ls -dt /var/folders/*/*/*/T/ResultBundle_*.xcresult 2>/dev/null | head -1)
echo "bundle: $RB"
if [ -n "$RB" ]; then
  xcrun xcresulttool get --path "$RB" --format json 2>/dev/null | head -40
fi
echo "=== COMPONENT LIST ==="
xcodebuild -listComponents 2>/dev/null | head -10 || xcodebuild -showComponent MetalToolchain 2>&1 | head -5
echo "=== INVESTIGATE_DONE ==="