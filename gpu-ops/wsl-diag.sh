#!/bin/bash
# Diagnose the WSL component state (runs on the MateBook Windows via ssh)
echo "=== FEATURE STATES ==="
dism /online /get-featureinfo /featurename:Microsoft-Windows-Subsystem-Linux 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | grep -E "State|名称|Name" | head -4
dism /online /get-featureinfo /featurename:VirtualMachinePlatform 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | grep -E "State|名称|Name" | head -4
echo "=== WSL.EXE ==="
ls -la /mnt/c/Windows/System32/wsl.exe 2>/dev/null || ls -la "C:/Windows/System32/wsl.exe" 2>/dev/null
echo "=== DISTRO DIR ==="
ls "/mnt/c/Users/HUAWEI/WSL/Ubuntu-24.04/" 2>/dev/null | head -5 || echo "(distro dir missing)"
du -sh "/mnt/c/Users/HUAWEI/WSL/Ubuntu-24.04/" 2>/dev/null | head -1
echo "=== WSL PACKAGE ==="
powershell -NoProfile -Command "Get-AppxPackage *Linux* | Select-Object Name,Version | Format-Table -AutoSize" 2>&1 | head -6
echo "=== DIAG_DONE ==="