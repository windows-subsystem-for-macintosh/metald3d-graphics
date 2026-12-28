#!/bin/bash
# Deploy the entrypoint fix, commit, rebuild the image, restart wsm-mac-g3 (MateBook WSL)
cd /home/huawei/wsm/iDroid || exit 1
cp /mnt/c/Users/HUAWEI/wsm-gpu-entrypoint.sh docker/wsm-gpu-entrypoint.sh
chmod +x docker/wsm-gpu-entrypoint.sh
bash -n docker/wsm-gpu-entrypoint.sh && echo entrypoint-syntax-ok
echo "=== GIT STATUS ==="
git status --porcelain
git add docker/wsm-gpu-entrypoint.sh
git -c user.name="WSM agent" -c user.email="wsm@local" commit -s -m "wsm: wait for the gpu-host socket before the handshake probe

The probe ran the moment gpu-host was backgrounded; loading the 185 MB
library takes seconds on a cold cache, and the probe's connect then met a
socket that did not exist yet (errno 2) and the entrypoint failed fast.
Wait up to 60 s for the socket, then handshake as before." 2>&1 | tail -2
git --no-pager log --oneline -3
echo "=== REBUILD IMAGE ==="
scripts/build-wsm-gpu-image.sh wsm-idroid:gpu-dev > /tmp/g1-image3.log 2>&1
echo "IMAGE_EXIT=$?"
tail -4 /tmp/g1-image3.log
echo "=== RESTART wsm-mac-g3 ==="
docker rm -f wsm-mac-g3 >/dev/null 2>&1 || true
bash /mnt/c/Users/HUAWEI/g3-run.sh 2>&1 | tail -22
echo "=== FIX_RESTART_DONE ==="