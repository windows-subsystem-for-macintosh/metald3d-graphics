#!/bin/bash
# Extract the builder run's key results (MateBook WSL)
LOG=/home/huawei/wsm/logs/g1-builder.log
echo "=== KEY MARKERS ==="
grep -n "BUILD_EXIT\|HARNESS_EXIT\|PROBE_EXIT\|GLIBC\|refus\|no graphics device\|status \|floor\|CAPABILIT\|feature" "$LOG" 2>/dev/null | head -25
echo "=== BUILDER LOG SIZE/M TIME ==="
ls -la --time-style=full-iso "$LOG" 2>/dev/null
echo "=== BUILD SECTION ==="
sed -n "/=== BUILD/,/=== HARNESS/p" "$LOG" 2>/dev/null | head -20
echo "=== HARNESS SECTION (head) ==="
sed -n "/=== HARNESS/,/=== HANDSHAKE/p" "$LOG" 2>/dev/null | head -16
echo "=== HANDSHAKE SECTION ==="
sed -n "/=== HANDSHAKE/,\$p" "$LOG" 2>/dev/null | head -22
echo "=== ARTIFACT MTIMES NOW ==="
ls -la --time-style=full-iso /home/huawei/wsm/iDroid/build/gpu/dist/lib/ /home/huawei/wsm/iDroid/build/gpu/host/bin/ 2>/dev/null
echo "=== MARKERS_DONE ==="