#!/bin/bash
# Diagnose the MetalToolchain download cancellation (runs on the MacBook)
echo "=== METAL STUB DIRECT ==="
/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin/metal --version 2>&1 | head -3
echo "=== ASSET SERVICES ==="
launchctl list 2>/dev/null | grep -i -E "asset|akd" | head -5
sudo launchctl list 2>/dev/null | grep -i -E "asset|akd" | head -5
echo "=== XCRESULT (sudo bundle) ==="
for rb in /var/folders/zz/*/T/ResultBundle_*.xcresult /var/folders/*/*/T/ResultBundle_*.xcresult; do
  [ -d "$rb" ] || continue
  echo "--- $rb ---"
  sudo xcrun xcresulttool get --path "$rb" --format json 2>/dev/null | python3 -c '
import json,sys
try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(0)
def walk(o, depth=0):
    if depth > 6: return
    if isinstance(o, dict):
        for k, v in o.items():
            if k in ("messages","note","summary","details","issue") and isinstance(v,(str,int)):
                print(f"{k}: {str(v)[:200]}")
            elif isinstance(v,(dict,list)):
                walk(v, depth+1)
    elif isinstance(o, list):
        for i in o[:5]:
            walk(i, depth+1)
walk(d)
' 2>/dev/null | head -10
done
echo "=== RETRY DOWNLOAD (verbose watch) ==="
timeout 120 xcodebuild -downloadComponent MetalToolchain 2>&1 | tail -3
echo "=== DIAG_METAL_DONE ==="