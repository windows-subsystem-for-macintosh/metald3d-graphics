#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# One-knob round: capture loginwindow's os_log through stderr.
#
# The 20:30 session round (--only loginwindow,logind + DT_MODE) stalled the
# boot: logind polled for 150 s, nothing else started. This round changes one
# knob — DT_MODE goes to loginwindow only, logind runs clean — so logind's
# session start proceeds and loginwindow's os_log lands on stderr, where the
# trap log captures it. 150 s; the container is stopped at the end.
#
#   bash g3-lw-stderr.sh [budget-seconds]
set -euo pipefail
umask 077
vol=wsm-macos-data-g3
img=wsm-idroid:gpu-dev
url=http://127.0.0.1:8081
budget=${1:-150}
[[ $budget =~ ^[0-9]+$ ]] || { echo "budget must be a number of seconds" >&2; exit 1; }
fail() { printf '%s\n' "$*" >&2; exit 1; }
status() { curl --noproxy '*' -fsS --max-time 3 "$url/api/status"; }
ready() {
  local s=${1//[[:space:]]/}
  [[ $s == *'"connected":true'* && $s == *'"power":true'* &&
     $s == *'"width":'[1-9]* && $s == *'"height":'[1-9]* && $s == *'"frames":'[1-9]* ]]
}
docker volume inspect "$vol" >/dev/null || fail "volume $vol missing"
owners=$(docker ps --filter "volume=$vol" --format '{{.Names}}')
[[ -z $owners ]] || fail "test volume in use by $owners. Stop it first: docker stop NAME."
image=$(docker image inspect -f '{{.Id}}' "$img")
[[ $image == sha256:a18566f44fca* ]] || fail "expected G2 v13 image (a18566f44fca), got $image"
args='--log frames,trap --only loginwindow --guest-env OS_ACTIVITY_DT_MODE=1 --system-env RB_DISABLE_GPU=1 --system-env CA_DISABLE_COMPUTE_BLUR=1 --system-env CA_DISABLE_BACKDROP_COMPUTE=1 --system-env CA_DISABLE_COMPUTE_COPY_BASE_MIP=1 --system-env CA_DISABLE_COMPUTE_DOWNSAMPLE_BLUR=1'
stamp=$(date +%Y%m%d-%H%M%S)
name="wsm-g3-lwstderr-$stamp"
dir="$HOME/wsm/logs/$name"
mkdir -p "$HOME/wsm/logs"
mkdir "$dir"
printf 'image=%s\nvolume=%s\nargs=%s\nbudget=%s\n' "$image" "$vol" "$args" "$budget" > "$dir/config"
cid=$(docker run -d --pull=never --name "$name" --restart=no --platform linux/arm64 \
  --security-opt seccomp=unconfined --log-driver json-file --log-opt max-size=64m --log-opt max-file=3 \
  -e WSM_PROFILE=macos -e WSM_GPU=lavapipe -e WSM_SURFACE_RAM=0 \
  -e WSM_PANEL=1280x800@128 -e IDROID_REFRESH=15 -e IDROID_ARGS="$args" \
  --mount "type=volume,src=$vol,dst=/data" -p 127.0.0.1:8081:8080 "$image")
echo "container=$name logs=$dir budget=${budget}s"
logger_pid=''
finish() {
  local result=$?
  trap - EXIT
  set +e
  echo "=== STDERR CAPTURES (DT_MODE routes loginwindow os_log here) ==="
  grep -E "\[pid [0-9]+ fd 2\]|write fd 2:" "$dir/container.log" | tail -150 || echo "(none)"
  echo "=== loginwindow TRAP ACTIVITY (last 20 completed syscalls) ==="
  grep -E "^\S+ +\[[0-9]+\] " "$dir/container.log" | grep -vE "write fd|strings:" | tail -20 | cut -c1-190 || true
  echo "=== FINAL PROCESS TABLE ==="
  docker exec "$name" sh -c 'ps -ax -o pid,ppid,user,comm' 2>/dev/null | grep -iE "loginwindow|WindowServer|logind|launchd" | head -8
  docker stop -t 15 "$cid" >/dev/null || { echo "Check container $name" >&2; result=1; }
  if [[ -n $logger_pid ]]; then
    kill "$logger_pid" 2>/dev/null
    wait "$logger_pid" 2>/dev/null
  fi
  exit "$result"
}
trap finish EXIT
trap 'exit 130' INT TERM
docker logs --timestamps -f "$cid" > "$dir/container.log" 2>&1 &
logger_pid=$!
end=$((SECONDS+budget))
got=0
while ((SECONDS < end)); do
  [[ $(docker inspect -f '{{.State.Running}}' "$cid") == true ]] || fail "guest stopped. See $dir/container.log"
  kill -0 "$logger_pid" 2>/dev/null || fail "log stream ended. See $dir/container.log"
  s=$(status 2>/dev/null) || s=unavailable
  printf '%s %s\n' "$(date -Is)" "$s" | tee -a "$dir/status.log"
  if (( ! got )) && ready "$s"; then
    if curl --noproxy '*' -fsS --max-time 5 "$url/frame.jpg" -o "$dir/first.jpg" &&
       [[ $(od -An -tx1 -N3 "$dir/first.jpg" | tr -d ' \n') == ffd8ff ]]; then
      got=1
      echo "JPEG received: $dir/first.jpg"
    fi
  fi
  sleep 5
done
echo "observation window ended (frames seen: $got)."
exit 2
