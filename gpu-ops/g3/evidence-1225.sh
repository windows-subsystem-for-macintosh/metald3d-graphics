#!/bin/bash
# Review 2026-12-25 step 1+2 evidence: g3-v2 results, container/volume state,
# panel files, image entrypoint vs the workspace copy. Runs on the dev machine;
# the payload executes inside the MateBook WSL. Read-only.
set -u
MB=HUAWEI@192.168.5.247
SSH_OPTS="-o ConnectTimeout=12 -o BatchMode=yes -o StrictHostKeyChecking=accept-new"

cat > /tmp/evidence-mb.sh <<'PAYLOAD_MB'
#!/bin/bash
# Runs inside the MateBook WSL (Ubuntu-24.04). Read-only evidence collection.
set -u
echo "=== DATE ==="; date
echo "=== CONTAINERS ==="
docker ps -a --format '{{.Names}}\t{{.Status}}\t{{.Image}}\t{{.ID}}' 2>&1
echo "=== IMAGES ==="
docker images --format '{{.Repository}}:{{.Tag}}\t{{.ID}}\t{{.CreatedSince}}' 2>&1 | head -12
echo "=== VOLUMES ==="
docker volume ls --format '{{.Name}}\t{{.Mountpoint}}' 2>&1
echo "=== G3 CONTAINER INSPECT ==="
docker inspect wsm-mac-g3 --format 'status={{.State.Status}} exit={{.State.ExitCode}} restartcount={{.RestartCount}} started={{.State.StartedAt}} finished={{.State.FinishedAt}} image={{.Config.Image}}' 2>&1
docker inspect wsm-mac-g3 --format '{{range .Mounts}}{{.Type}} {{.Name}} -> {{.Destination}}{{println}}{{end}}' 2>&1
echo "=== G2 TEST CONTAINER STATE ==="
docker inspect wsm-mac-g2test --format 'status={{.State.Status}} exit={{.State.ExitCode}} image={{.Config.Image}}' 2>&1
echo "=== DISK ==="
df -h / | tail -1
docker system df 2>/dev/null | head -5
echo "=== LOGS DIR ==="
ls -la /home/huawei/wsm/logs/ 2>/dev/null
echo "=== G3-V2.LOG FULL ($(wc -l < /home/huawei/wsm/logs/g3-v2.log 2>/dev/null || echo 0) lines) ==="
cat /home/huawei/wsm/logs/g3-v2.log 2>/dev/null || echo "(missing)"
echo "=== G3-V2.LOG END ==="
echo "=== G3-V1 LOG TAIL (old round, for contrast) ==="
tail -12 /home/huawei/wsm/logs/g3-run.log 2>/dev/null || echo "(no g3-run.log)"
echo "=== DOCKER LOGS wsm-mac-g3 SIZE ==="
docker logs wsm-mac-g3 2>&1 | wc -l
echo "=== DOCKER LOGS wsm-mac-g3 HEAD 25 ==="
docker logs wsm-mac-g3 2>&1 | head -25
echo "=== DOCKER LOGS wsm-mac-g3 KEY MARKERS ==="
docker logs wsm-mac-g3 2>&1 | grep -n -E "wsm-gpu|handshake|FATAL|mac-panel|fwprep|Panel|panel|WindowServer|loginwindow|SkyLight|frames|swap|IDFB|surface" | head -70
echo "=== DOCKER LOGS wsm-mac-g3 TAIL 50 ==="
docker logs wsm-mac-g3 2>&1 | tail -50
echo "=== PANEL FILES IN wsm-macos-data-g3 ==="
docker run --rm -v wsm-macos-data-g3:/data:ro --entrypoint sh wsm-idroid:gpu-dev -c '
echo "--- /data/mac-panel:"; cat /data/mac-panel 2>/dev/null || echo "(missing)"
echo "--- /data/.mac-panel-applied:"; cat /data/.mac-panel-applied 2>/dev/null || echo "(missing)"
echo "--- /data top:"; ls -la /data/ 2>/dev/null
echo "--- display override files:"
find /data/root/private/var -maxdepth 3 -iname "*display*" 2>/dev/null | head
grep -rl "1280" /data/root/private/var/root/ 2>/dev/null | head -3
' 2>&1 | head -40
echo "=== PANEL FILES END ==="
echo "=== ENTRYPOINT MD5 IN IMAGE (gpu-dev and prev1) ==="
docker run --rm --entrypoint md5sum wsm-idroid:gpu-dev /opt/idroid/docker/wsm-gpu-entrypoint.sh 2>&1
docker run --rm --entrypoint md5sum wsm-idroid:gpu-dev-prev1 /opt/idroid/docker/wsm-gpu-entrypoint.sh 2>&1
echo "=== IKERNEL MD5 IN IMAGE ==="
docker run --rm --entrypoint md5sum wsm-idroid:gpu-dev /usr/local/bin/ikernel 2>&1
echo "=== API STATUS 8081 ==="
curl -s -m 5 http://127.0.0.1:8081/api/status 2>/dev/null || echo "(8081 not answering)"
echo
echo "=== EVIDENCE_DONE ==="
PAYLOAD_MB

echo "########## MATEBOOK ($MB) ##########"
if scp -O $SSH_OPTS /tmp/evidence-mb.sh "$MB":evidence-mb.sh >/dev/null 2>&1; then
  timeout 300 ssh $SSH_OPTS "$MB" "wsl.exe -d Ubuntu-24.04 -- bash /mnt/c/Users/HUAWEI/evidence-mb.sh" 2>&1 | iconv -f UTF-16LE -t UTF-8 2>/dev/null || \
  timeout 300 ssh $SSH_OPTS "$MB" "wsl.exe -d Ubuntu-24.04 -- bash /mnt/c/Users/HUAWEI/evidence-mb.sh" 2>&1
else
  echo "MATEBOOK_UNREACHABLE (scp failed)"
fi
echo
echo "LOCAL ENTRYPOINT MD5 (for comparison with the image):"
md5sum "$(dirname "$0")/../g1/wsm-gpu-entrypoint.sh"
echo "EVIDENCE_ALL_DONE"
