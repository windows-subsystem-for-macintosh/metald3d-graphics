#!/bin/bash
# v10 results, Reentrancy string origin, shared cache location, iDroid checkout on MateBook.
set -u
VOL=wsm-macos-data-g3
IMG=wsm-idroid:gpu-dev

echo "=== LOGS DIR ==="
ls -la /home/huawei/wsm/logs/ 2>/dev/null
echo "=== V10 LOGS FULL TAIL ==="
for f in /home/huawei/wsm/logs/*v10*; do
  [ -f "$f" ] || continue
  echo "--- $f ---"
  tail -40 "$f"
done
echo "=== GREP ALL LOGS: MTLCompiler / bootstrap / Reentrancy ==="
grep -l "MTLCompiler\|CompilerService" /home/huawei/wsm/logs/*.log 2>/dev/null | head
for f in /home/huawei/wsm/logs/*.log; do
  [ -f "$f" ] || continue
  n=$(grep -c -i "compiler" "$f" 2>/dev/null || true)
  [ "${n:-0}" -gt 0 ] && echo "$f: compiler-mentions=$n"
done
grep -h -i "compiler" /home/huawei/wsm/logs/*.log 2>/dev/null | sort -u | head -15
echo "=== V8 LOG: bootstrap traps? ==="
for f in /home/huawei/wsm/logs/*v8*; do
  [ -f "$f" ] || continue
  echo "--- $f ---"
  grep -i "bootstrap" "$f" | head -10
  grep -o "mach_[a-z_0-9]*" "$f" 2>/dev/null | sort | uniq -c | sort -rn | head -15
done
echo "=== SHARED CACHE FIND ==="
docker run --rm -v "$VOL":/data --entrypoint sh "$IMG" -c '
find /data/root -maxdepth 7 \( -name "*shared_cache*" -o -name "*dyld_cache*" \) 2>/dev/null | head
ls /data/root/System/Library/Caches/ 2>/dev/null | head
' 2>&1
echo "=== MATEBOOK iDROID CHECKOUT ==="
cd /home/huawei/wsm/iDroid 2>/dev/null && {
  git log --oneline -3 2>/dev/null
  git status --short 2>/dev/null | head -5
  grep -rn "Reentrancy" kernel/ guest/ 2>/dev/null | head -5
  grep -rn "bootstrap_lookup\|BootstrapLookup" kernel/*.cpp kernel/*.h 2>/dev/null | head -5
} || echo NO_IDROID_CHECKOUT
echo "=== ENTRYPOINT TAIL (ikernel launch) ==="
sed -n '80,240p' /home/huawei/wsm/wsm-gpu-entrypoint-g2.sh
echo SCAN3_DONE
