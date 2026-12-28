#!/bin/bash
# vmcompute start type, in-box WSL bits, try starting vmcompute (dev side)
M="ssh -o ConnectTimeout=12 -o BatchMode=yes HUAWEI@192.168.5.247"
echo "=== vmcompute config ==="
$M "sc qc vmcompute" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | grep -E "START_TYPE|启动类型" | head -2
echo "=== lxss dir (in-box WSL bits) ==="
$M "dir C:\\Windows\\System32\\lxss" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | tail -8
echo "=== TRY START vmcompute ==="
$M "net start vmcompute" 2>&1 | iconv -f GBK -t UTF-8 2>/dev/null | head -3
echo "=== WSL LIST AFTER ==="
$M "wsl.exe -l -v" 2>&1 | iconv -f UTF-16LE -t UTF-8 2>/dev/null | head -5
echo "=== DIAG5_DONE ==="