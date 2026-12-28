#!/bin/bash
# Schedule the detached WSL MSI install task (dev side)
M="ssh -o ConnectTimeout=12 -o BatchMode=yes HUAWEI@192.168.5.247"
echo "=== CREATE+RUN TASK ==="
$M "schtasks /create /tn WSMInstallWsl /tr \"powershell -NoProfile -ExecutionPolicy Bypass -File C:\\Users\\HUAWEI\\install-wsl-msi2.ps1\" /sc once /st 23:59 /rl highest /f && schtasks /run /tn WSMInstallWsl" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | head -4
echo "=== TASK STARTED ==="