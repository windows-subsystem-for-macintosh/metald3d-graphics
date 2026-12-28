#!/bin/bash
# Full post-recovery state check, simple calls (dev side)
M="ssh -o ConnectTimeout=15 -o ServerAliveInterval=15 HUAWEI@192.168.5.247"
echo "=== KERNEL/OS ==="
$M "wsl.exe -d Ubuntu-24.04 -- uname -rm" 2>&1 | head -2
$M "wsl.exe -d Ubuntu-24.04 -- head -2 /etc/os-release" 2>&1 | head -3
echo "=== /dev/dxg /dev/dri ==="
$M "wsl.exe -d Ubuntu-24.04 -- ls -l /dev/dxg /dev/dri" 2>&1 | head -4
echo "=== DOCKER INFO ==="
$M "wsl.exe -d Ubuntu-24.04 -- docker info --format {{.Architecture}}" 2>&1 | head -2
echo "=== CONTAINERS ==="
$M "wsl.exe -d Ubuntu-24.04 -- docker ps -a" 2>&1 | head -8
echo "=== NFS MOUNT ==="
$M "wsl.exe -d Ubuntu-24.04 -- mount" 2>&1 | grep spx-nfs | head -2 || echo "(nfs not mounted)"
echo "=== WSL VERSION ==="
$M "wsl.exe --version" 2>&1 | head -8
echo "=== POSTRECOVERY2_DONE ==="