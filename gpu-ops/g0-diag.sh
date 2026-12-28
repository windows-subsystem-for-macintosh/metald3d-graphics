#!/bin/bash
# G0 diagnostics after instance-termination window (runs in MateBook WSL)
echo "=== UPTIME ==="; uptime
echo "=== HOLDER ==="; tail -3 /home/huawei/wsm/session-alive.log 2>&1; echo "count=$(wc -l < /home/huawei/wsm/session-alive.log 2>/dev/null)"
echo "=== LOGS DIR ==="; ls -la /home/huawei/wsm/logs/ 2>&1 | head -12
echo "=== RUSTLOG ==="; head -25 /home/huawei/wsm/logs/g0-rust-sources.log 2>&1
echo "=== BOOKWORMLOG ==="; tail -25 /home/huawei/wsm/logs/g0-bookworm.log 2>&1
echo "=== CARGO ==="; ls -d /home/huawei/.cargo /home/huawei/.rustup 2>&1
echo "=== DOCKER ==="; for i in $(seq 1 30); do docker info >/dev/null 2>&1 && break; sleep 2; done
docker ps --format '{{.Names}} {{.Status}}' 2>&1
docker ps -a --filter name=wsm-vk --format '{{.Names}} {{.Status}}' 2>&1
echo "=== WORKSRC ==="; ls /home/huawei/wsm/iDroid/work/src 2>&1
echo "=== G0_DIAG_DONE ==="