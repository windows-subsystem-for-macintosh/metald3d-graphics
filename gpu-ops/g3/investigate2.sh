#!/bin/bash
# Investigate the container restart pattern and frame flow (MateBook WSL)
echo "=== DOCKER EVENTS (last 40 min) ==="
timeout 20 docker events --since 40m --until now --filter container=wsm-mac-g3 --filter event=start --filter event=die --filter event=create 2>&1 | head -15 &
EV_PID=$!
sleep 3
kill $EV_PID 2>/dev/null
timeout 15 docker events --since 40m --filter container=wsm-mac-g3 2>&1 | head -20
echo "=== STARTUP COUNT IN LOGS ==="
docker logs wsm-mac-g3 2>&1 | grep -c "handshake passed"
docker logs wsm-mac-g3 2>&1 | grep -n -E "FATAL|signal|Segmentation|exit|Aborted" | head -10
echo "=== LOG HEAD (first 12 lines of this container's history) ==="
docker logs wsm-mac-g3 2>&1 | head -12
echo "=== WINDOWSERVER/SKYLIGHT PROCESS STATE ==="
docker exec wsm-mac-g3 sh -c 'ps aux 2>/dev/null | head -20 || ps -ef 2>/dev/null | head -20' 2>&1 | head -22
echo "=== INVESTIGATE2_DONE ==="