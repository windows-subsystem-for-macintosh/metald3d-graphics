#!/bin/bash
# Download the MetalToolchain .aar directly (runs on the MacBook)
cd ~ || exit 1
URL="https://updates.cdn-apple.com/MobileAssets2026/mobileassets/022-22746/669FD65D-1C64-4B7C-B4B8-F73CDD319834/com_apple_MobileAsset_MetalToolchain/D04F5D6B-7BFF-41ED-9E3E-D793E2A50B22.aar"
rm -f ~/metal-toolchain.aar ~/metal-dl3.log
nohup curl -sS -o ~/metal-toolchain.aar "$URL" > ~/metal-dl3.log 2>&1 &
echo "CURL_PID=$!"
sleep 15
ls -la ~/metal-toolchain.aar 2>/dev/null
head -3 ~/metal-dl3.log 2>/dev/null
echo "=== DL_LAUNCHED ==="