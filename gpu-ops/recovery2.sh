#!/bin/bash
# Post-shutdown recovery: docker up, iOS parked, builder relaunched (MateBook WSL)
echo "=== WAIT DOCKER ==="
for i in $(seq 1 45); do docker info >/dev/null 2>&1 && break; sleep 2; done
docker info --format '{{.Architecture}} Mem={{.MemTotal}}' 2>&1
echo "=== PARK WSM-IOS (avoid a CPU storm during the build) ==="
docker update --restart=no wsm-ios 2>&1 | head -1
timeout 90 docker stop wsm-ios 2>&1 | head -1
echo "=== START BUILDER ==="
docker start wsm-gpu-builder >/dev/null 2>&1 && echo "builder container started" || echo "builder start failed"
echo "=== LAUNCH BUILDER SCRIPT ==="
cd /home/huawei/wsm || exit 1
: > logs/g1-builder.log
setsid nohup bash /mnt/c/Users/HUAWEI/g1-builder.sh > /home/huawei/wsm/logs/g1-builder.log 2>&1 &
echo "BUILDER_PID=$!"
sleep 5
uptime
echo "=== RECOVERY2_DONE ==="