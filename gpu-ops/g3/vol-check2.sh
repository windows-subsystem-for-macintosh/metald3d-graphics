#!/bin/bash
# Check the G3 volume copy status (MateBook WSL)
echo "=== VOLCOPY LOG ==="
tail -5 /home/huawei/wsm/logs/g3-vol-copy.log 2>/dev/null
echo "=== VOLUMES ==="
for i in $(seq 1 20); do docker info >/dev/null 2>&1 && break; sleep 2; done
docker volume ls --format '{{.Name}}' 2>&1 | head -6
echo "=== COPY PROC ==="
ps -eo pid,etime,args | grep -E "cp -R|vol-copy" | grep -v grep | head -3
echo "=== VOLCHECK2_DONE ==="