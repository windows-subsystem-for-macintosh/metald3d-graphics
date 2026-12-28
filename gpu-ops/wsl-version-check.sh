#!/bin/bash
# Answer: current WSL version facts + job states (MateBook Windows side + WSL side)
echo "=== WINDOWS SIDE ==="
wsl.exe --version 2>&1 | head -4 || true
wsl.exe -l -v 2>&1 | head -4
echo "=== WSL SIDE ==="
uname -rm
head -2 /etc/os-release
echo "=== JOB STATES ==="
tail -3 /home/huawei/wsm/logs/g3-vol-copy.log 2>/dev/null
echo ---G3RUN---
tail -4 /home/huawei/wsm/logs/g3-run.log 2>/dev/null
echo ---LOAD---
uptime
echo ---CONTAINERS---
for i in $(seq 1 15); do docker info >/dev/null 2>&1 && break; sleep 2; done
docker ps -a --format '{{.Names}} | {{.Status}}' 2>&1 | head -6
echo "=== WSLVER_DONE ==="