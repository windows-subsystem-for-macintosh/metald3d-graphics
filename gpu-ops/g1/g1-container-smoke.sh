#!/bin/bash
# G1 container smoke: the GPU image runs its parts on bookworm + the handshake probe
# inside the container (glibc compatibility of the host-built artifacts).
# Runs in MateBook WSL.
echo "=== IMAGE ==="
docker images wsm-idroid --format '{{.Repository}}:{{.Tag}} {{.ID}} {{.Size}}' 2>&1
echo "=== CONTAINER SMOKE ==="
docker run --rm --name wsm-gpu-smoke --security-opt seccomp=unconfined \
  --entrypoint bash wsm-idroid:gpu-dev -c '
echo "--- parts ---"
ls -la /opt/idroid/gpu/bin/ /opt/idroid/gpu/lib/ 2>&1
echo "--- vulkan ICDs ---"
ls /usr/share/vulkan/icd.d/ 2>&1 | head -6
export VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/lvp_icd.json
echo "--- start gpu-host ---"
rm -f /tmp/gpu.sock
/opt/idroid/gpu/bin/gpu-host -v --surface-ram 0 /tmp/gpu.sock > /tmp/host.log 2>&1 &
HPID=$!
sleep 3
echo "--- probe (two rounds) ---"
if timeout 150 /opt/idroid/gpu/bin/gpu-link-probe /tmp/gpu.sock; then
  echo CONTAINER_PROBE_PASS
else
  echo CONTAINER_PROBE_FAIL
fi
kill $HPID 2>/dev/null || true
echo "--- host log tail ---"
tail -12 /tmp/host.log 2>&1
' 2>&1
echo "=== SMOKE_DONE ==="