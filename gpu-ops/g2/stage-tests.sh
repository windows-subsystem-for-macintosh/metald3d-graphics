#!/bin/bash
# Stage the G2 test sources from the MateBook worktree to the NFS export (dev WSL)
set -eu
NFS=/home/kanoyami/spx_workspace/20inf_axion/work/hakios26_port/nfs_mac_build/wsm-gpu
mkdir -p "$NFS/tests-guest"
for f in metaldev.m metaltri.m metaltri.metal metalsurf.m metalfetch.m; do
  ssh -o ConnectTimeout=15 HUAWEI@192.168.5.247 "wsl.exe -d Ubuntu-24.04 -- cat /home/huawei/wsm/iDroid/tests/guest/$f" > "$NFS/tests-guest/$f"
  echo "staged $f: $(wc -c < "$NFS/tests-guest/$f") bytes"
done
ls -la "$NFS/tests-guest/"
echo "=== STAGE_TESTS_DONE ==="