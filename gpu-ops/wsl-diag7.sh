#!/bin/bash
# wsl.exe version info, recent hotfixes, update state (dev side)
M="ssh -o ConnectTimeout=12 -o BatchMode=yes HUAWEI@192.168.5.247"
echo "=== wsl.exe VERSION INFO ==="
$M "powershell -NoProfile -Command \"(Get-Item C:\\Windows\\System32\\wsl.exe).VersionInfo | Format-List FileVersion,ProductVersion,FileDescription,CompanyName\"" 2>&1 | tr -d '\r' | head -6
echo "=== RECENT HOTFIXES ==="
$M "powershell -NoProfile -Command \"Get-HotFix | Sort-Object InstalledOn -Descending | Select-Object -First 6 HotFixId,InstalledOn | Format-Table -AutoSize\"" 2>&1 | tr -d '\r' | head -9
echo "=== OTHER wsl.exe ==="
$M "dir C:\\Windows\\SysWOW64\\wsl.exe 2>nul & dir C:\\Windows\\System32\\Linux 2>nul & dir C:\\Program Files\\WindowsApps\\*Linux* 2>nul" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | head -8
echo "=== PROBE7_DONE ==="