#!/bin/bash
# Reboot the MateBook and wait for WSL to come back (dev side)
M="ssh -o ConnectTimeout=12 -o BatchMode=yes HUAWEI@192.168.5.247"
echo "=== REBOOTING ==="
$M "shutdown /r /t 10 /c \"WSM: clean reboot after OS upgrade - WSL re-init\"" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | head -2
echo "reboot sent; waiting 150s..."
sleep 150
echo "=== REACHABILITY ==="
for i in $(seq 1 12); do
  R=$($M "echo UP" 2>&1 | head -1)
  case "$R" in
    *UP*) echo "reachable after attempt $i"; break ;;
  esac
  sleep 20
done
echo "=== WSL STATE ==="
$M "wsl.exe -l -v" 2>&1 | iconv -f UTF-16LE -t UTF-8 2>/dev/null | head -5
echo "=== WSL KERNEL ==="
$M "wsl.exe -d Ubuntu-24.04 -- uname -rm" 2>&1 | iconv -f UTF-16LE -t UTF-8 2>/dev/null | head -2
echo "=== REBOOT_CHECK_DONE ==="