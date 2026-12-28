#!/bin/bash
# Extended retry for MateBook ssh recovery (10 min window)
for i in $(seq 1 10); do
  R=$(timeout 25 ssh -o ConnectTimeout=12 HUAWEI@192.168.5.247 "echo WIN_OK" 2>&1 | head -1)
  echo "$(date +%H:%M:%S) TRY$i: $R"
  case "$R" in
    *WIN_OK*) echo RECOVERED; break ;;
  esac
  sleep 55
done
echo EXTENDED_RETRY_DONE