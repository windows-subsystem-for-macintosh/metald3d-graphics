#!/bin/bash
# Check the bundle build progress (runs on the MacBook)
echo "=== LOG ==="
tail -8 ~/wsm-gpu-bundle.log 2>/dev/null
ls -la ~/wsm-gpu-bundle.log 2>/dev/null
echo "=== WORK DIR ==="
ls ~/wsm-gpu-build/ 2>/dev/null | head -5
du -sh ~/wsm-gpu-build/reims-vgpu 2>/dev/null
echo "=== PROCS ==="
ps -eo pid,pcpu,args | grep -E "make|clang|cp -R|lipo|codesign" | grep -v grep | head -6
echo "=== CHECK_DONE ==="