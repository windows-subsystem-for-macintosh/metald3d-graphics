#!/bin/bash
# Retry ssh to the MateBook until it responds (dev WSL)
for i in $(seq 1 10); do
  R=$(timeout 20 ssh -o ConnectTimeout=12 HUAWEI@192.168.5.247 "echo WIN_OK" 2>&1 | head -1)
  echo "$(date +%H:%M:%S) TRY$i: $R"
  case "$R" in
    *WIN_OK*) echo RECOVERED; break ;;
  esac
  sleep 30
done
echo RETRY_DONE