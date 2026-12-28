#!/bin/bash
# Why is the asset download cancelled? (runs on the MacBook)
echo "=== XCODEBUILD COMPONENT FLAGS ==="
xcodebuild -help 2>&1 | grep -i -B1 -A2 "component\|downloadComponent" | head -15
echo "=== ASSET SERVICE LOGS (last 5 min) ==="
log show --last 5m --predicate 'process == "akd" OR process == "assetd" OR process == "com.apple.AssetCache"' --info 2>/dev/null | grep -i -E "metal|cancel|error|fail|denied" | head -15
echo "=== MOBILEASSET LOGS ==="
log show --last 5m --predicate 'eventMessage CONTAINS "MetalToolchain" OR eventMessage CONTAINS "MobileAsset"' --info 2>/dev/null | tail -12
echo "=== XCODEBUILD LOG DIR ==="
ls -dt ~/Library/Logs/Xcodebuild* 2>/dev/null | head -2
echo "=== WHY_DONE ==="