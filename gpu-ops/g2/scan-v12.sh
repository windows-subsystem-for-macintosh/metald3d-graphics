#!/bin/bash
# Deep scan: MTLCompilerService Info.plist, launchd cache parse, dyld layout, Reentrancy string.
set -u
VOL=wsm-macos-data-g3
IMG=wsm-idroid:gpu-dev

echo "=== dyld dir ==="
docker run --rm -v "$VOL":/data --entrypoint sh "$IMG" -c '
ls -la /data/root/System/Library/dyld/ 2>/dev/null | head
echo "--- /usr/lib top ---"
ls /data/root/usr/lib/ 2>/dev/null | head -30
echo "--- libxpc? ---"
ls -la /data/root/usr/lib/libxpc* /data/root/usr/lib/system/libxpc* 2>/dev/null || echo NO_STANDALONE_LIBXPC
echo "--- Metal.framework V&A ---"
ls /data/root/System/Library/Frameworks/Metal.framework/Versions/A/ 2>/dev/null
ls /data/root/System/Library/Frameworks/Metal.framework/Versions/A/Metal 2>/dev/null && echo METAL_BINARY_PRESENT
' 2>&1

echo "=== MTLCompilerService Info.plist (plistlib) ==="
docker run --rm -i -v "$VOL":/data --entrypoint python3 "$IMG" - <<'PY'
import plistlib
p = "/data/root/System/Library/Frameworks/Metal.framework/Versions/A/XPCServices/MTLCompilerService.xpc/Contents/Info.plist"
d = plistlib.load(open(p, "rb"))
for k, v in d.items():
    print(k, "=", repr(v)[:300])
PY

echo "=== launchd cache parse ==="
docker run --rm -i -v "$VOL":/data --entrypoint python3 "$IMG" - <<'PY'
import plistlib
for path in ("/data/root/System/Library/xpc/launchd.plist",
             "/data/root/System/Library/xpc/launchd.plist.orig"):
    try:
        d = plistlib.load(open(path, "rb"))
    except Exception as e:
        print(path, "PARSE_FAIL", e); continue
    print("---", path)
    print("top keys:", sorted(d.keys()))
    for sect in ("LaunchDaemons", "LaunchAgents", "XPCServices", "Services"):
        v = d.get(sect)
        if isinstance(v, dict):
            print(sect, "count:", len(v))
            hits = [k for k in v if "compiler" in k.lower() or "metal" in k.lower() or "xpc" in k.lower()]
            print("  hits:", hits[:20])
        elif v is not None:
            print(sect, "type:", type(v).__name__, "len:", len(v) if hasattr(v, "__len__") else "-")
    # scan all string values for 'compiler'
    def walk(o, trail=""):
        if isinstance(o, dict):
            for k, v in o.items():
                if isinstance(k, str) and ("compiler" in k.lower() or "MTLCompiler" in k):
                    print("KEY HIT:", trail + "/" + str(k)[:120])
                walk(v, trail + "/" + str(k)[:60])
        elif isinstance(o, list):
            for i, v in enumerate(o[:5000]):
                walk(v, trail)
        elif isinstance(o, str):
            if "MTLCompiler" in o or "metal.compiler" in o.lower():
                print("VAL HIT:", trail, "=", o[:160])
    walk(d)
PY

echo "=== Reentrancy string search ==="
docker run --rm -v "$VOL":/data --entrypoint sh "$IMG" -c '
for f in /data/root/usr/lib/libxpc.dylib /data/root/System/Library/Frameworks/Metal.framework/Versions/A/Metal; do
  [ -f "$f" ] && { echo "--- $f"; grep -a -o "Reentrancy[^\"]*" "$f" | head -3; }
done
echo "--- MTLCompilerService binary ---"
B=/data/root/System/Library/Frameworks/Metal.framework/Versions/A/XPCServices/MTLCompilerService.xpc/Contents/MacOS/MTLCompilerService
ls -la "$B" 2>/dev/null
[ -f "$B" ] && { grep -a -c "MTLCompilerService" "$B"; grep -a -o "Reentrancy[^\"]*" "$B" | head -3; }
echo "--- any file containing Reentrancy avoided (bounded search) ---"
grep -ral "Reentrancy avoided" /data/root/usr/lib/ 2>/dev/null | head -5
' 2>&1

echo "=== default.metallib locations ==="
docker run --rm -v "$VOL":/data --entrypoint sh "$IMG" -c '
find /data/root/usr/libexec /data/root/System/Library -maxdepth 3 -name "*.metallib" 2>/dev/null | head -10
echo "--- main volume check ---"
' 2>&1
docker run --rm -v wsm-macos-data:/data2 --entrypoint sh "$IMG" -c '
find /data2/root/usr/libexec -maxdepth 2 -name "*.metallib" 2>/dev/null | head
ls -la /data2/root/usr/libexec/default.metallib 2>/dev/null || echo MAIN_VOL_NO_DEFAULT_METALLIB
' 2>&1

echo "=== entrypoint script ==="
cat /home/huawei/wsm/wsm-gpu-entrypoint-g2.sh 2>/dev/null | head -80
echo SCAN2_DONE
