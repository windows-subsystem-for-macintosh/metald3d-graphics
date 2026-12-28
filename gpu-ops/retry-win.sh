#!/bin/bash
# Retry loop for MateBook Windows ssh recovery (runs on dev WSL)
for i in 1 2 3 4 5 6 7 8; do
  R=$(timeout 25 ssh -o ConnectTimeout=12 HUAWEI@192.168.5.247 "echo WIN_OK" 2>&1 | head -1)
  echo "TRY$i: $R"
  case "$R" in
    *WIN_OK*) echo RECOVERED; break ;;
  esac
  sleep 45
done
echo RETRY_LOOP_DONE