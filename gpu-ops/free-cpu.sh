#!/bin/bash
# Free the CPU: inspect ikernel parents, kill orphans, stop wsm-ios if needed
echo "=== IKERNEL PARENTS ==="
ps -eo pid,ppid,pcpu,etime,args | grep ikernel | grep -v grep | head -10
echo "=== KILL ORPHANED IKERNELS (ppid 1, older than 5 min) ==="
for p in $(ps -eo pid,ppid,etimes,args | grep ikernel | grep -v grep | awk '$2==1 && $3>300 {print $1}'); do
  echo "killing orphan $p"
  kill -9 "$p" 2>/dev/null
done
sleep 2
echo "=== LOAD NOW ==="
uptime
echo "=== WSM-IOS STATE ==="
for i in $(seq 1 15); do docker info >/dev/null 2>&1 && break; sleep 2; done
timeout 40 docker ps -a --filter name=wsm-ios --format '{{.Names}} | {{.Status}}' 2>&1
echo "=== FREE_CPU_DONE ==="