#!/bin/bash
# Store WSL install paths check (dev side)
M="ssh -o ConnectTimeout=12 -o BatchMode=yes HUAWEI@192.168.5.247"
echo "=== WINGET ==="
$M "winget --version" 2>&1 | tr -d '\r' | head -2
echo "=== FULL DISM FEATUREINFO ==="
$M "dism /online /get-featureinfo /featurename:Microsoft-Windows-Subsystem-Linux" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | head -20
echo "=== WSL PACKAGES IN IMAGE ==="
$M "dism /online /get-packages /format:list" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | grep -i -B1 -A2 "linux\|subsystem\|wsl" | head -20
echo "=== PROVISIONED PACKAGES ==="
$M "powershell -NoProfile -Command \"Get-AppxProvisionedPackage -Online | Where-Object DisplayName -like '*Linux*' | Select-Object DisplayName,Version | Format-Table -AutoSize\"" 2>&1 | tr -d '\r' | head -5
echo "=== DIAG10_DONE ==="