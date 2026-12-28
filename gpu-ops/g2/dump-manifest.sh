#!/bin/bash
# Dump the full manifest structure to find the asset file entry
M=/System/Library/AssetsV2/com_apple_MobileAsset_MetalToolchain/com_apple_MobileAsset_MetalToolchain.xml
echo "=== SIZE ==="
wc -c "$M"
echo "=== KEYS ==="
grep -o -E "<key>[^<]+</key>" "$M" | sort -u | head -30
echo "=== FILE-LIKE ENTRIES ==="
grep -E "File|URL|Path|Name|Size" "$M" | head -20
echo "=== FULL TAIL ==="
tail -c 1500 "$M"
echo ""
echo "=== DUMP_DONE ==="