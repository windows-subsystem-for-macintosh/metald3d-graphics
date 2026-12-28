#!/bin/bash
# WSL status and web-download install attempt (dev side)
M="ssh -o ConnectTimeout=12 -o BatchMode=yes HUAWEI@192.168.5.247"
echo "=== wsl.exe --status ==="
$M "wsl.exe --status" 2>&1 | iconv -f UTF-16LE -t UTF-8 2>/dev/null | head -10
echo "=== wsl.exe --install --web-download ==="
timeout 240 $M "wsl.exe --install --web-download" 2>&1 | iconv -f UTF-16LE -t UTF-8 2>/dev/null | head -20
echo "WEB_INSTALL_RC=$?"
echo "=== WSL LIST AFTER ==="
$M "wsl.exe -l -v" 2>&1 | iconv -f UTF-16LE -t UTF-8 2>/dev/null | head -5
echo "=== DIAG9_DONE ==="