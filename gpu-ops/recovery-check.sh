#!/bin/bash
# Recovery check: VM state, builder container, builder log (MateBook WSL)
echo "=== VM ==="; uptime
echo "=== HOLDER ==="; tail -1 /home/huawei/wsm/session-alive.log 2>/dev/null; echo "count=$(wc -l < /home/huawei/wsm/session-alive.log 2>/dev/null)"
echo "=== BUILDER CONTAINER ==="
for i in $(seq 1 30); do docker info >/dev/null 2>&1 && break; sleep 2; done
docker ps -a --filter name=wsm-gpu-builder --format '{{.Names}} {{.Status}}' 2>&1
echo "=== BUILDER LOG TAIL ==="
tail -12 /home/huawei/wsm/logs/g1-builder.log 2>/dev/null
echo "=== BUILDER PROC ==="
pgrep -af g1-builder.sh 2>/dev/null | head -2 || echo "builder script not running"
echo "=== RECOVERY_DONE ==="