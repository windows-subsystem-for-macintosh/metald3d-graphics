#!/bin/bash
# Run wsl.exe --install and capture the result (dev side)
M="ssh -o ConnectTimeout=12 -o BatchMode=yes HUAWEI@192.168.5.247"
echo "=== wsl.exe --install ==="
timeout 280 $M "wsl.exe --install" 2>&1 | iconv -f UTF-16LE -t UTF-8 2>/dev/null | head -15
echo "INSTALL_RC=$?"
echo "=== WSL LIST AFTER ==="
$M "wsl.exe -l -v" 2>&1 | iconv -f UTF-16LE -t UTF-8 2>/dev/null | head -5
echo "=== INSTALL_DONE ==="