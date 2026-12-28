#!/bin/bash
# Clean G3 state check (MateBook WSL)
echo "=== CONTAINER STATE ==="
docker inspect wsm-mac-g3 --format 'status={{.State.Status}} started={{.State.StartedAt}} restarts={{.RestartCount}} exit={{.State.ExitCode}} oom={{.State.OOMKilled}}' 2>&1
echo "=== CONTAINER LOGS (tail 45, unfiltered) ==="
docker logs --tail 45 wsm-mac-g3 2>&1
echo "=== STATE_CHECK_DONE ==="