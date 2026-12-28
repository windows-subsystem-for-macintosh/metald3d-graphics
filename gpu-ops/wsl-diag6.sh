#!/bin/bash
# Appx WSL packages and lxss/tools content (dev side)
M="ssh -o ConnectTimeout=12 -o BatchMode=yes HUAWEI@192.168.5.247"
echo "=== APPX PACKAGES (Linux/WSL) ==="
$M "powershell -NoProfile -Command \"Get-AppxPackage | Format-Table Name,Version -AutoSize\"" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | grep -i -E "linux|wsl|subsystem" | head -6
echo "=== lxss/tools ==="
$M "dir C:\\Windows\\System32\\lxss\\tools" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | tail -6
echo "=== lxss full ==="
$M "dir /s /b C:\\Windows\\System32\\lxss" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | head -12
echo "=== DIAG6_DONE ==="