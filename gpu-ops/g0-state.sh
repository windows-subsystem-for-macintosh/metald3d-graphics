#!/bin/bash
# G0 state probe — runs INSIDE MateBook WSL (Ubuntu-24.04, user huawei)
echo "=== WHOAMI ==="; whoami; hostname; uptime
echo "=== MEM ==="; free -h | head -2
echo "=== DISK ==="; df -h / /home 2>/dev/null | head -4
echo "=== HOLDER ==="; tail -2 /home/huawei/wsm/session-alive.log 2>&1; echo "count=$(wc -l < /home/huawei/wsm/session-alive.log 2>/dev/null)"
echo "=== DXG ==="; ls -l /dev/dxg /dev/dri 2>&1
echo "=== DOCKER ==="; for i in $(seq 1 30); do docker info >/dev/null 2>&1 && break; sleep 2; done
docker info --format '{{.Architecture}} Mem={{.MemTotal}} Driver={{.Driver}}' 2>&1
docker ps -a --format '{{.Names}} | {{.Status}} | {{.Image}}' 2>&1
echo "=== VOLUMES ==="; docker volume ls --format '{{.Name}} {{.Driver}}' 2>&1
echo "=== IMAGES ==="; docker images --format '{{.Repository}}:{{.Tag}} {{.ID}} {{.Size}}' 2>&1 | head -10
echo "=== WORKTREE ==="
cd /home/huawei/wsm/iDroid 2>/dev/null || { echo "NO_WORKTREE"; }
if [ -d .git ] || [ -f .git ]; then
  echo "branch=$(git branch --show-current 2>&1)"
  echo "HEAD=$(git rev-parse HEAD 2>&1)"
  git --no-pager log --oneline -6 2>&1
  echo "--- status ---"; git status --porcelain 2>&1 | head -20
  echo "--- diffstat ---"; git --no-pager diff --stat 2>&1 | tail -5
  echo "--- upstream-remote ---"; git remote -v 2>&1 | head -2
fi
echo "=== GPU_DIR ==="; ls /home/huawei/wsm/iDroid/gpu 2>&1; echo "--- host ---"; ls /home/huawei/wsm/iDroid/gpu/host 2>&1 | head -25
echo "=== GITMODULES ==="; cat /home/huawei/wsm/iDroid/.gitmodules 2>&1
echo "=== SOURCES.LOCK ==="; cat /home/huawei/wsm/iDroid/gpu/sources.lock 2>&1
echo "=== SCRIPTS ==="; ls /home/huawei/wsm/iDroid/scripts 2>&1; ls /home/huawei/wsm/iDroid/docker 2>&1
echo "=== TOOLCHAIN ==="
for t in rustc cargo cmake gcc g++ make ninja python3 vulkaninfo glslangValidator pkg-config; do
  if command -v $t >/dev/null 2>&1; then echo "$t: $($t --version 2>&1 | head -1)"; else echo "$t: MISSING"; fi
done
echo "=== APT_CANDIDATES ==="
apt-cache policy libvulkan1 mesa-vulkan-drivers vulkan-tools 2>/dev/null | grep -E '^[a-z]|Candidate' | head -12
echo "=== G0_STATE_DONE ==="