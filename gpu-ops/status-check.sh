#!/bin/bash
# Light status check without dockerd (MateBook WSL)
echo "=== BUILDER LOG ==="
tail -8 /home/huawei/wsm/logs/g1-builder.log 2>/dev/null
echo "=== TOP PROCESSES ==="
ps -eo pid,pcpu,etime,args --sort=-pcpu 2>/dev/null | head -10
echo "=== COUNTS ==="
echo "builder scripts: $(pgrep -cf g1-builder.sh 2>/dev/null || echo 0)"
echo "cargo: $(pgrep -c cargo 2>/dev/null || echo 0)"
echo "rustc: $(pgrep -c rustc 2>/dev/null || echo 0)"
echo "clang: $(pgrep -c clang 2>/dev/null || echo 0)"
echo "=== STATUS_DONE ==="