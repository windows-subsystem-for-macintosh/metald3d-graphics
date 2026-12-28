#!/bin/bash
# Try the download in the GUI session context; search Xcode.app for the real compiler
echo "=== DISK ==="
df -h / | tail -1
echo "=== ASUSER DOWNLOAD ATTEMPT (backgrounded, logged) ==="
rm -f ~/metal-dl.log
sudo launchctl asuser 501 bash -c 'xcodebuild -downloadComponent MetalToolchain > /Users/bytedance/metal-dl.log 2>&1' &
DL_PID=$!
sleep 25
head -10 ~/metal-dl.log 2>/dev/null
ps -p $DL_PID > /dev/null 2>&1 && echo "download still running (pid $DL_PID)" || echo "download process ended"
echo "=== SEARCH XCODE.APP FOR METAL TOOLCHAIN ARTIFACTS ==="
find /Applications/Xcode.app/Contents/Developer -maxdepth 5 -iname "*metaltoolchain*" 2>/dev/null | head -5
find /Applications/Xcode.app/Contents/Developer -maxdepth 6 -name "metallib" -type f 2>/dev/null | head -5
find /Applications/Xcode.app/Contents/Developer -maxdepth 6 -name "metal" -type f 2>/dev/null | head -8
echo "=== COMPILER LIBS ==="
ls /Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/lib/ 2>/dev/null | grep -i metal | head -8
echo "=== ASUSER_DONE ==="