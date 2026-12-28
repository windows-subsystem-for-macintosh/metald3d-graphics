#!/bin/bash
# Find the MateBook: probe candidate IPs and its hostname (dev WSL)
echo "=== CANDIDATE SSH PROBES ==="
for ip in 192.168.5.155 192.168.5.158; do
  echo "--- $ip ---"
  timeout 10 ssh -o ConnectTimeout=6 -o BatchMode=yes -o StrictHostKeyChecking=accept-new HUAWEI@$ip "hostname" 2>&1 | head -2
done
echo "=== MDNS/NAME ==="
ping -c 2 -W 2 DESKTOP-FS5IFNH.local 2>&1 | tail -2
getent hosts DESKTOP-FS5IFNH.local 2>&1 | head -2
echo "=== SUBNET PING SWEEP (.140-.254, parallel-ish) ==="
for i in $(seq 140 254); do
  (ping -c 1 -W 1 192.168.5.$i >/dev/null 2>&1 && echo "192.168.5.$i up") &
done
wait
echo "=== FIND_DONE ==="