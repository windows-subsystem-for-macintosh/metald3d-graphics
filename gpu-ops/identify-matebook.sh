#!/bin/bash
# Identify the MateBook among the live hosts (dev WSL)
for ip in 192.168.5.155 192.168.5.158 192.168.5.236 192.168.5.240 192.168.5.242 192.168.5.249 192.168.5.250; do
  echo "--- $ip ---"
  timeout 12 ssh -o BatchMode=yes -o ConnectTimeout=6 -o StrictHostKeyChecking=accept-new HUAWEI@$ip "hostname; echo KEY_OK" 2>&1 | tail -2
done
echo "=== KNOWN_HOSTS entries for candidates ==="
ssh-keygen -F 192.168.5.155 2>/dev/null | head -2
ssh-keygen -F 192.168.5.158 2>/dev/null | head -2
echo "=== IDENTIFY_DONE ==="