#!/bin/bash
# Service states, WSL start retry, event log (dev side)
M="ssh -o ConnectTimeout=12 -o BatchMode=yes HUAWEI@192.168.5.247"
echo "=== SERVICE STATES ==="
$M "sc query HvHost" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | grep -E "STATE|状态" | head -2
$M "sc query vmcompute" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | grep -E "STATE|状态" | head -2
echo "=== WSL LIST RETRY ==="
$M "wsl.exe -l -v" 2>&1 | iconv -f UTF-16LE -t UTF-8 2>/dev/null | head -5
echo "=== WSL EVENT LOG NAMES ==="
$M "wevtutil el" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | grep -i -E "linux|wsl|subsystem" | head -5
echo "=== RECENT WSL EVENTS ==="
$M "wevtutil qe Microsoft-Windows-Subsystems-Linux/Admin /c:5 /rd:true /f:text" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | head -20
echo "=== DIAG4_DONE ==="