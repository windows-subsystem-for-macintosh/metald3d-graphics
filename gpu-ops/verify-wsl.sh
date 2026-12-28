#!/bin/bash
# Verify WSL after MSI install (dev side)
M="ssh -o ConnectTimeout=15 -o ServerAliveInterval=15 HUAWEI@192.168.5.247"
echo "=== wsl --status ==="
$M "wsl.exe --status" 2>&1 | iconv -f UTF-16LE -t UTF-8 2>/dev/null | head -8
echo "=== wsl -l -v ==="
$M "wsl.exe -l -v" 2>&1 | iconv -f UTF-16LE -t UTF-8 2>/dev/null | head -5
echo "=== distro kernel ==="
$M "wsl.exe -d Ubuntu-24.04 -- uname -rm" 2>&1 | iconv -f UTF-16LE -t UTF-8 2>/dev/null | head -2
echo "=== distro os ==="
$M "wsl.exe -d Ubuntu-24.04 -- head -2 /etc/os-release" 2>&1 | iconv -f UTF-16LE -t UTF-8 2>/dev/null | head -3
echo "=== VERIFY_DONE ==="