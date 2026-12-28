#!/bin/bash
# v13: the full G2 verification sweep on the persisted image (fixed ikernel +
# turn-embedded bundle + embedded-metallib tests). Four tests serial, direct launch.
#
# Regression semantics (the 12-25 review): the script exits non-zero when any
# test times out, exits non-zero, lacks its completion marker, or shows a
# comparison failure (non-zero wrong-pixel/word counts, FAIL lines). Each
# test's complete docker log is kept untruncated under the outputs directory;
# the summary log carries only filtered excerpts.
set -u
G2SRC=/home/huawei/wsm/g2-bin
VOL=wsm-macos-data-g3
IMG=wsm-idroid:gpu-dev
NAME=wsm-mac-g2test
LOG=/home/huawei/wsm/logs/g2-v13.log
OUTDIR=/home/huawei/wsm/logs/g2-v13-outputs
FAILURES=0

exec > "$LOG" 2>&1
echo "=== v13 START $(date) ==="
docker images | grep wsm-idroid | head -4
mkdir -p "$OUTDIR"

run_one() {
  local T=$1 MAXWAIT=$2 MARKER=$3
  echo "=== RUN $T (max $((MAXWAIT * 10))s) ==="
  docker rm -f "$NAME" >/dev/null 2>&1
  docker run -d --name "$NAME" --platform linux/arm64 \
    --security-opt seccomp=unconfined \
    -e WSM_PROFILE=macos -e WSM_GPU=lavapipe -e IDROID_REFRESH=15 -e WSM_PANEL=1280x800@128 \
    -v "$VOL":/data -p 127.0.0.1:8082:8080 \
    "$IMG" "/usr/local/bin/$T" >/dev/null || { echo "$T: docker run failed"; FAILURES=$((FAILURES + 1)); return 1; }
  local i ST bad=0
  for i in $(seq 1 "$MAXWAIT"); do
    sleep 10
    ST=$(docker inspect -f '{{.State.Status}}' "$NAME" 2>/dev/null)
    [ "$ST" != "running" ] && break
  done
  docker logs "$NAME" > "$OUTDIR/$T.log" 2>&1
  if [ "$ST" = "running" ]; then
    echo "$T: TIMEOUT after $((MAXWAIT * 10))s (partial log kept: $OUTDIR/$T.log)"
    docker rm -f "$NAME" >/dev/null 2>&1
    FAILURES=$((FAILURES + 1))
    echo "=== $T END ==="
    return 1
  fi
  echo "$T final status: $(docker inspect -f '{{.State.Status}} exit={{.State.ExitCode}}' "$NAME" 2>/dev/null)"
  echo "--- excerpt of $OUTDIR/$T.log ---"
  grep -E "^$T:|PROBE|handshake|FATAL|ikernel:|done|wrong|FAIL" "$OUTDIR/$T.log" | head -40
  local EXIT
  EXIT=$(docker inspect -f '{{.State.ExitCode}}' "$NAME" 2>/dev/null)
  [ "$EXIT" = "0" ] || { echo "$T: FAIL exit=$EXIT"; bad=1; }
  grep -qE "$MARKER" "$OUTDIR/$T.log" || { echo "$T: FAIL no completion marker matching '$MARKER'"; bad=1; }
  if grep -qE "[1-9][0-9]* of [0-9]+ (pixels|words) wrong|: FAIL$|metadata wrong|shader [1-9][0-9]*,|alias [1-9][0-9]*,|surface [1-9][0-9]*$" "$OUTDIR/$T.log"; then
    echo "$T: FAIL comparison:"
    grep -nE "[1-9][0-9]* of [0-9]+ (pixels|words) wrong|: FAIL$|metadata wrong|shader [1-9][0-9]*,|alias [1-9][0-9]*,|surface [1-9][0-9]*$" "$OUTDIR/$T.log" | head -8
    bad=1
  fi
  if [ "$bad" = "0" ]; then echo "$T: PASS"; else FAILURES=$((FAILURES + 1)); fi
  echo "=== $T END ==="
  return "$bad"
}

# Markers: metaldev prints "metaldev: done"; the three rendering tests print a
# bare "done" on its own line when every read-back value is right.
run_one metaldev 24 "metaldev: done"
run_one metaltri 120 "^done$"
run_one metalsurf 90 "^done$"
run_one metalfetch 120 "^done$"
echo "=== V13_ALL_DONE $(date) failures=$FAILURES outputs=$OUTDIR ==="
[ "$FAILURES" -eq 0 ] || exit 1
