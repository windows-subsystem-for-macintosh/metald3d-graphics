#!/bin/bash
# Probe the MateBook's network presence (runs on dev WSL)
echo "=== PING ==="
ping -c 4 -W 3 192.168.5.247 2>&1 | tail -3
echo "=== TCP PORTS ==="
for p in 22 445 3389 135 8080; do
  if timeout 6 bash -c "exec 3<>/dev/tcp/192.168.5.247/$p" 2>/dev/null; then
    echo "port $p: OPEN"
  else
    echo "port $p: closed/filtered/timeout"
  fi
done
echo "=== SSH VERBOSE (15s) ==="
timeout 20 ssh -v -o ConnectTimeout=10 -o BatchMode=yes HUAWEI@192.168.5.247 "echo OK" 2>&1 | tail -8
echo "=== PROBE_DONE ==="