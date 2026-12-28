#!/bin/bash
# Quick reachability + boot time + WSL state (dev side)
ping -c 2 -W 2 192.168.5.247 >/dev/null 2>&1 && echo "PING OK" || echo "PING FAIL"
M="ssh -o ConnectTimeout=10 -o BatchMode=yes HUAWEI@192.168.5.247"
echo "=== LAST BOOT ==="
$M "powershell -NoProfile -Command \"Get-CimInstance Win32_OperatingSystem | Select-Object LastBootUpTime | Format-List\"" 2>&1 | tr -d '\r' | head -3
echo "=== UPTIME ==="
$M "net statistics workstation | findstr /I \"Statistics\"" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | head -2
echo "=== WSL STATE ==="
$M "wsl.exe -l -v" 2>&1 | iconv -f UTF-16LE -t UTF-8 2>/dev/null | head -4
echo "=== PROBE_DONE ==="