#!/bin/bash
# Kill the ikernel CPU storm (no docker dependency)
echo "=== BEFORE ==="
ps -eo pid,ppid,pcpu,etimes,args | grep -E "ikernel" | grep -v grep | head -12
echo "=== KILLING ALL IKERNELS ==="
pkill -9 -x ikernel 2>/dev/null && echo "pkill sent" || echo "no ikernels matched"
sleep 3
echo "=== AFTER ==="
uptime
ps -eo pid,ppid,pcpu,etimes,args --sort=-pcpu 2>/dev/null | head -8
echo "=== KILL_DONE ==="