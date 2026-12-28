#!/bin/bash
# Batch checks for the MetalToolchain problem (runs on the MacBook)
echo "=== RAW DOWNLOAD ATTEMPT (full output) ==="
xcodebuild -downloadComponent MetalToolchain 2>&1 | head -20
echo "=== SOFTWAREUPDATE METAL ==="
softwareupdate --list 2>&1 | grep -i -B1 -A1 metal | head -8 || echo "(none listed)"
echo "=== OTHER XCODES / CLT ==="
ls -d /Applications/Xcode*.app 2>/dev/null
ls /Library/Developer/ 2>/dev/null
ls /Library/Developer/CommandLineTools/usr/bin/metal 2>/dev/null || echo "(no CLT metal)"
echo "=== CONSOLE SESSION ==="
who 2>/dev/null | head -3
launchctl print gui/$(id -u) 2>/dev/null | head -3 || echo "(no gui session for this uid)"
echo "=== BATCH_DONE ==="