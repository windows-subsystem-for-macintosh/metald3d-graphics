#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# MateBook Ubuntu-24.04 WSL. Only boot/hz60/trace/session start a container.
# No deletion, no input injection, no credentials, no change to the original volume.
set -euo pipefail
umask 077
mode=${1:-status}
url=http://127.0.0.1:8081
vol=wsm-macos-data-g3
img=wsm-idroid:gpu-dev
fail() { printf '%s\n' "$*" >&2; exit 1; }
status() { curl --noproxy '*' -fsS --max-time 3 "$url/api/status"; }
ready() {
  local s=${1//[[:space:]]/}
  [[ $s == *'"connected":true'* && $s == *'"power":true'* &&
     $s == *'"width":'[1-9]* && $s == *'"height":'[1-9]* && $s == *'"frames":'[1-9]* ]]
}
summary() {
  awk '
  /IOConnectCall IOMobileFramebufferShim type [0-9]+ selector [0-9]+ / {
      for(i=1;i<NF;i++) if($i=="selector") {n[$(i+1)]++; break}
  }
  /IOConnectCall IOSurfaceRoot type [0-9]+ selector 58 / {surface++}
  /frame info: swap [0-9]+ given with timestamps/ {parsed++}
  END {printf "IOMFB size8=%d power12=%d begin4=%d end5=%d sel6=%d notify72=%d mask73=%d info74=%d IOSurface58=%d parsedSwapEnd=%d\n",n[8],n[12],n[4],n[5],n[6],n[72],n[73],n[74],surface,parsed}' "$1"
}
hz=15
detail='--log frames'
budget=300
temporary=0
case "$mode" in
  status) s=$(status) || fail '8081 unavailable'; echo "$s"; ready "$s" || exit 2; exit 0 ;;
  summary) summary "${2:?provide a saved trace log}"; exit 0 ;;
  boot) ;;
  hz60) hz=60 ;;
  trace) detail='--log frames,trap,missing --only WindowServer'; temporary=1; budget=150 ;;
  session) detail='--log frames,trap --only loginwindow,logind --guest-env OS_ACTIVITY_DT_MODE=1'; temporary=1; budget=150 ;;
  *) fail 'usage: bash g3-v9.sh [status|boot|trace|session|hz60|summary LOG]' ;;
esac
args="$detail --system-env RB_DISABLE_GPU=1 --system-env CA_DISABLE_COMPUTE_BLUR=1 --system-env CA_DISABLE_BACKDROP_COMPUTE=1 --system-env CA_DISABLE_COMPUTE_COPY_BASE_MIP=1 --system-env CA_DISABLE_COMPUTE_DOWNSAMPLE_BLUR=1"
image=$(docker image inspect -f '{{.Id}}' "$img")
[[ $image == sha256:a18566f44fca* ]] || fail "Expected G2 v13 (a18566f44fca), got $image. Verify before changing baseline."
docker volume inspect "$vol" >/dev/null
owners=$(docker ps --filter "volume=$vol" --format '{{.Names}}')
[[ -z $owners ]] || fail "Test volume in use by $owners. No changes made."
docker run --rm --pull=never --entrypoint sh --mount "type=volume,src=$vol,dst=/data,readonly" "$image" -ec '
  test -f /data/root/.system-volume && test -f /data/root/private/var/.data-volume &&
  test "$(cat /data/mac-panel)" = 1280x800@128 &&
  test "$(cat /data/.mac-panel-applied)" = 1280x800@128
' || fail 'Expected initialized G3 test volume and panel markers.'
stamp=$(date +%Y%m%d-%H%M%S)
name="wsm-g3-v9-$mode-$stamp"
dir="$HOME/wsm/logs/$name"
mkdir -p "$HOME/wsm/logs"
mkdir "$dir"
printf 'image=%s\nvolume=%s\nrefresh=%s\nargs=%s\n' "$image" "$vol" "$hz" "$args" > "$dir/config"
cid=$(docker run -d --pull=never --name "$name" --restart=no --platform linux/arm64 \
  --security-opt seccomp=unconfined --log-driver json-file --log-opt max-size=64m --log-opt max-file=3 \
  -e WSM_PROFILE=macos -e WSM_GPU=lavapipe -e WSM_SURFACE_RAM=0 \
  -e WSM_PANEL=1280x800@128 -e IDROID_REFRESH="$hz" -e IDROID_ARGS="$args" \
  --mount "type=volume,src=$vol,dst=/data" -p 127.0.0.1:8081:8080 "$image")
echo "container=$name logs=$dir"
logger_pid=''
finish() {
  local result=$?
  trap - EXIT
  set +e
  if ((temporary)); then
    docker stop -t 15 "$cid" >/dev/null || { echo "Check container $name" >&2; result=1; }
  else
    echo "To release the test volume after viewing: docker stop $name"
  fi
  if [[ -n $logger_pid ]]; then
    kill "$logger_pid" 2>/dev/null
    wait "$logger_pid" 2>/dev/null
  fi
  if [[ $mode == trace ]]; then
    summary "$dir/container.log" | tee "$dir/counts"
    echo 'Check the trace for startup, missing sections and logger errors before interpreting zero counts.'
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
  [[ $(docker inspect -f '{{.State.Running}}' "$cid") == true ]] || fail "Guest stopped. See $dir/container.log"
  kill -0 "$logger_pid" 2>/dev/null || fail "Log stream ended. See $dir/container.log"
  s=$(status 2>/dev/null) || s=unavailable
  printf '%s %s\n' "$(date -Is)" "$s" | tee -a "$dir/status.log"
  if (( ! got )) && ready "$s"; then
    if curl --noproxy '*' -fsS --max-time 5 "$url/frame.jpg" -o "$dir/first.jpg" &&
       [[ $(od -An -tx1 -N3 "$dir/first.jpg" | tr -d ' \n') == ffd8ff ]]; then
      got=1
      echo "JPEG received. Inspect it visually: $dir/first.jpg"
      if (( ! temporary )); then echo "On MateBook Windows open $url/"; break; fi
    fi
  fi
  sleep 5
done
docker top "$cid" -eo pid,comm > "$dir/processes.txt" || true
if grep -Eq 'metal(step|dev|tri|surf|fetch)' "$dir/processes.txt"; then
  echo 'Old G2 test processes detected. Check launchd test jobs before drawing conclusions.'
fi
if (( ! got )); then echo 'No valid panel JPEG within the observation window.'; exit 2; fi
