#!/bin/bash
# OS build confirmation and feature re-assertion (dev side)
M="ssh -o ConnectTimeout=12 -o BatchMode=yes HUAWEI@192.168.5.247"
echo "=== OS BUILD ==="
$M "powershell -NoProfile -Command \"Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,BuildNumber | Format-List\"" 2>&1 | tr -d '\r' | head -5
echo "=== RE-ASSERT FEATURES ==="
$M "dism /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /featurename:VirtualMachinePlatform /all /norestart" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | tail -6
echo "=== WSL STATE AFTER ==="
$M "wsl.exe -l -v" 2>&1 | iconv -f UTF-16LE -t UTF-8 2>/dev/null | head -4
echo "=== DIAG8_DONE ==="