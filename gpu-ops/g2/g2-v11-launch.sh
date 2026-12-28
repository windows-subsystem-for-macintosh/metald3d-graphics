#!/bin/bash
# Detached launcher for v11 (runs on the MateBook WSL via wsl.exe).
nohup bash /mnt/c/Users/HUAWEI/g2-v11.sh >/home/huawei/wsm/logs/g2-v11.boot.log 2>&1 &
echo "LAUNCHED $!"
