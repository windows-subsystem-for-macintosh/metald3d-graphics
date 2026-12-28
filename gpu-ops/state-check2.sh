#!/bin/bash
# Full state assessment after the overnight gap (MateBook WSL)
echo "=== VM ==="; uptime
echo "=== HOLDER ==="; tail -1 /home/huawei/wsm/session-alive.log 2>/dev/null; echo "count=$(wc -l < /home/huawei/wsm/session-alive.log 2>/dev/null)"
echo "=== DOCKER ==="
for i in $(seq 1 45); do docker info >/dev/null 2>&1 && break; sleep 2; done
docker info --format '{{.Architecture}} Mem={{.MemTotal}}' 2>&1
docker ps -a --format '{{.Names}} | {{.Status}}' 2>&1
echo "=== BUILDER LOG ==="
tail -15 /home/huawei/wsm/logs/g1-builder.log 2>/dev/null
echo "=== BUILD ARTIFACTS ==="
du -sh /home/huawei/wsm/iDroid/build/ctgt-bookworm 2>/dev/null || echo "no ctgt-bookworm"
ls /home/huawei/wsm/iDroid/build/gpu/dist/lib/ 2>/dev/null
ls /home/huawei/wsm/iDroid/build/gpu/host/bin/ 2>/dev/null
echo "=== TOOLCHAINS IN BUILDER CONTAINER ==="
timeout 20 docker exec wsm-gpu-builder ls /root/.rustup/toolchains/ 2>&1 | head -3
echo "=== WORKTREE ==="
cd /home/huawei/wsm/iDroid && git --no-pager log --oneline -3 2>&1
echo "=== STATE_DONE ==="