#!/bin/bash
# Monitor the G3 macOS boot (MateBook WSL)
echo "=== CONTAINER LOGS (tail 40) ==="
docker logs --tail 40 wsm-mac-g3 2>&1
echo "=== SKYLIGHT/Metal/abort LINES ==="
docker logs wsm-mac-g3 2>&1 | grep -i -E "skylight|metal|abort|signal|frame|windowserver|loginwindow|finder" | tail -15
echo "=== API STATUS (8081) ==="
curl -s --max-time 5 http://127.0.0.1:8081/api/status 2>&1 | head -3
echo "=== MONITOR_DONE ==="