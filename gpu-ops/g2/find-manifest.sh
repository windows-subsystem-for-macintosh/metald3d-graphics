#!/bin/bash
# Find the MetalToolchain asset manifest and its download URL; parse the xcresult
echo "=== MANIFEST LOCATIONS ==="
find /System/Library/AssetsV2 /Library/AssetsV2 /Library/Developer -maxdepth 4 -name "*MetalToolchain*" 2>/dev/null | head -8
echo "=== MANIFEST CONTENT (urls) ==="
M=$(find /System/Library/AssetsV2 /Library/AssetsV2 -maxdepth 4 -name "com_apple_MobileAsset_MetalToolchain.xml" 2>/dev/null | head -1)
echo "manifest: $M"
[ -n "$M" ] && grep -o -E "https?://[^<\"]+" "$M" 2>/dev/null | head -6
[ -n "$M" ] && head -c 1200 "$M" 2>/dev/null
echo ""
echo "=== XCRESULT FULL PARSE (latest) ==="
RB=$(ls -dt /var/folders/1m/*/T/ResultBundle_2026-25-12_11-3*.xcresult 2>/dev/null | head -1)
echo "bundle: $RB"
[ -n "$RB" ] && xcrun xcresulttool get --path "$RB" --format json 2>/dev/null | python3 -c '
import json, sys
d = json.load(sys.stdin)
def walk(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            walk(v, path + "/" + k)
    elif isinstance(o, list):
        for i, x in enumerate(o[:8]):
            walk(x, path + f"[{i}]")
    elif isinstance(o, str) and len(o) > 3 and any(w in o.lower() for w in ("cancel", "error", "fail", "denied", "metal")):
        print(path[-80:], "=>", o[:300])
walk(d)
' 2>/dev/null | head -12
echo "=== MANIFEST_DONE ==="