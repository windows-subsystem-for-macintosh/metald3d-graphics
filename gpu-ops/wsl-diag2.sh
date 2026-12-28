#!/bin/bash
# Diagnose WSL component state from the dev side (ssh into MateBook Windows/cmd)
M="ssh -o ConnectTimeout=12 -o BatchMode=yes HUAWEI@192.168.5.247"
echo "=== FEATURE: Subsystem-Linux ==="
$M "dism /online /get-featureinfo /featurename:Microsoft-Windows-Subsystem-Linux" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | grep -E "State|状态" | head -3
echo "=== FEATURE: VirtualMachinePlatform ==="
$M "dism /online /get-featureinfo /featurename:VirtualMachinePlatform" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | grep -E "State|状态" | head -3
echo "=== wsl.exe presence ==="
$M "dir C:\\Windows\\System32\\wsl.exe" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | tail -3
echo "=== distro dir ==="
$M "dir C:\\Users\\HUAWEI\\WSL\\Ubuntu-24.04" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | tail -6
echo "=== appx WSL packages ==="
$M "powershell -NoProfile -Command \"Get-AppxPackage *Linux*,*WSL* | Select-Object Name,Version | Format-Table -AutoSize\"" 2>&1 | head -8
echo "=== boot time / uptime ==="
$M "systeminfo | findstr /C:\"Boot Time\" /C:\"启动时间\"" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | head -2
echo "=== WSLDIAG_DONE ==="