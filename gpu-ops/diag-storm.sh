#!/bin/bash
# Diagnose: container states, iOS ikernel storm, builder toolchain stall
echo "=== DOCKER PS ==="
for i in $(seq 1 20); do docker info >/dev/null 2>&1 && break; sleep 2; done
timeout 30 docker ps -a --format '{{.Names}} | {{.Status}}' 2>&1 | head -8
echo "=== IOS CONTAINER LOGS ==="
timeout 30 docker logs --tail 12 wsm-ios 2>&1 | head -14
echo "=== IKERNEL CGROUPS ==="
for p in 2132 2114 1502 2151 1385 1506; do
  cg=$(cat /proc/$p/cgroup 2>/dev/null | head -1 | cut -d: -f3)
  echo "pid $p: cgroup=$cg"
done
echo "=== BUILDER TOOLCHAIN STATE ==="
timeout 30 docker exec wsm-gpu-builder bash -c 'ls /root/.rustup/toolchains/ 2>/dev/null; du -sh /root/.rustup 2>/dev/null; ps -eo pid,etime,pcpu,args | grep -E "rustup|cargo|curl" | grep -v grep | head -5' 2>&1
echo "=== DIAG_DONE ==="