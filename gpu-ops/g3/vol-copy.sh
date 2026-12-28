#!/bin/bash
# Create the G3 test volume as a copy of the macOS volume (MateBook WSL)
set -eu
echo "=== VOLUMES BEFORE ==="
docker volume ls --format '{{.Name}}' | head -6
if docker volume inspect wsm-macos-data-g3 >/dev/null 2>&1; then
  echo "test volume already exists"
else
  echo "=== COPYING (29.7G, background-ish) ==="
  for i in $(seq 1 30); do docker info >/dev/null 2>&1 && break; sleep 2; done
  docker run --rm -v wsm-macos-data:/src:ro -v wsm-macos-data-g3:/dst alpine sh -c '
    cp -R /src/. /dst/ && echo COPY_DONE && du -sh /dst
  ' 2>&1 | tail -3
fi
docker volume ls --format '{{.Name}}' | head -6
echo "=== VOLCOPY_DONE ==="