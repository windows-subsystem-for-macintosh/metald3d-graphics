#!/bin/bash
# Deeper WSL state diagnosis (dev side, ssh into MateBook cmd)
M="ssh -o ConnectTimeout=12 -o BatchMode=yes HUAWEI@192.168.5.247"
echo "=== FULL DISM (Subsystem-Linux) ==="
$M "dism /online /get-featureinfo /featurename:Microsoft-Windows-Subsystem-Linux" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | tail -8
echo "=== BOOT TIME ==="
$M "wmic os get lastbootuptime /value" 2>&1 | tr -d '\r' | head -3
echo "=== WSL/VM SERVICES ==="
$M "sc query type= service state= all | findstr /I \"wsl vmcompute hvhost lxss\"" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | head -10
echo "=== PENDING REBOOT MARKERS ==="
$M "reg query \"HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Component Based Servicing\\RebootPending\"" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | head -4
$M "reg query \"HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\WindowsUpdate\\Auto Update\\RebootRequired\"" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | head -4
echo "=== WSLINSTALL HELP ==="
$M "wsl.exe --install --help" 2>&1 | iconv -f UTF-16LE -t UTF-8 2>/dev/null | head -8
echo "=== DIAG3_DONE ==="