#!/bin/bash
# Restart the asset service, retry the download, search for existing toolchain content
echo "=== ASSET DIR STATE ==="
ls -la /System/Library/AssetsV2/com_apple_MobileAsset_MetalToolchain/ 2>&1 | head -8
echo "=== KICKSTART mobileassetd ==="
sudo launchctl kickstart -k system/com.apple.mobileassetd 2>&1 | head -2
sleep 3
echo "=== RETRY DOWNLOAD (60s watch) ==="
rm -f ~/metal-dl4.log
xcodebuild -downloadComponent MetalToolchain > ~/metal-dl4.log 2>&1 &
DL=$!
sleep 45
head -6 ~/metal-dl4.log 2>/dev/null
ps -p $DL > /dev/null 2>&1 && echo "still running" || echo "ended"
echo "=== SEARCH EXISTING TOOLCHAIN CONTENT ==="
find /Library/Developer /System/Library/AssetsV2 -maxdepth 5 -iname "*metaltoolchain*" 2>/dev/null | head -8
find /Library/Developer /System/Library/AssetsV2 -maxdepth 5 -name "OSX*.xctoolchain" 2>/dev/null | head -5
find /Applications/Xcode.app -maxdepth 6 -name "metallib" -type f 2>/dev/null | head -3
echo "=== SEARCH_DONE ==="