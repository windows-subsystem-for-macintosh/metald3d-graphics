#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Boots the G3 test volume with the window-probe agent installed and captures
# its evidence. Runs on the MateBook WSL (Ubuntu-24.04). Install first:
#
#   bash g3-probe-deploy.sh install
#   bash g3-probe-boot.sh [budget-seconds]   # default 180
#
# The observation window ends by stopping the container, so the test volume is
# free for the next round. Every panel frame that arrives during the window is
# saved (first.jpg, then frame-N.jpg); the colour change at t=2s must produce
# a visibly different frame for the diagnosis to mean anything.
set -euo pipefail
umask 077
vol=wsm-macos-data-g3
img=wsm-idroid:gpu-dev
url=http://127.0.0.1:8081
budget=${1:-180}
[[ $budget =~ ^[0-9]+$ ]] || { echo "budget must be a number of seconds" >&2; exit 1; }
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
docker volume inspect "$vol" >/dev/null || fail "volume $vol missing"
owners=$(docker ps --filter "volume=$vol" --format '{{.Names}}')
[[ -z $owners ]] || fail "test volume in use by $owners. Stop it first: docker stop NAME."
docker run --rm --pull=never --entrypoint sh --mount "type=volume,src=$vol,dst=/data,readonly" \
  "$img" -ec '
  test -x /data/root/usr/libexec/dev-wsm-window-probe &&
  { test -f /data/root/System/Library/LaunchAgents/dev.wsm.window-probe.plist ||
    test -f /data/root/System/Library/LaunchDaemons/dev.wsm.window-probe.plist; } &&
  cat /data/root/System/Library/LaunchAgents/dev.wsm.window-probe.plist \
      /data/root/System/Library/LaunchDaemons/dev.wsm.window-probe.plist 2>/dev/null |
    grep -q RunAtLoad
' || fail 'window probe not installed. Run: bash g3-probe-deploy.sh install'
image=$(docker image inspect -f '{{.Id}}' "$img")
[[ $image == sha256:a18566f44fca* ]] || fail "expected G2 v13 image (a18566f44fca), got $image"
# No --guest-env OS_ACTIVITY_DT_MODE here on purpose: the 20:30 session round
# (DT_MODE on the traced loginwindow/logind) is the round whose boot stalled,
# and the probe reports through stderr and its /g2out files, not os_log.
args='--log frames,trap,missing --only dev-wsm-window-probe --system-env RB_DISABLE_GPU=1 --system-env CA_DISABLE_COMPUTE_BLUR=1 --system-env CA_DISABLE_BACKDROP_COMPUTE=1 --system-env CA_DISABLE_COMPUTE_COPY_BASE_MIP=1 --system-env CA_DISABLE_COMPUTE_DOWNSAMPLE_BLUR=1'
stamp=$(date +%Y%m%d-%H%M%S)
name="wsm-g3-probe-$stamp"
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
  if [[ -n $logger_pid ]]; then
    kill "$logger_pid" 2>/dev/null
    wait "$logger_pid" 2>/dev/null
  fi
  echo "=== PROBE LINES IN container.log ==="
  if grep -q 'window-probe' "$dir/container.log"; then
    grep 'window-probe' "$dir/container.log" | tail -60
  else
    echo "(none: the probe never reached stderr or never started)"
  fi
  echo "=== PROBE LOG FILE (container /tmp, best effort) ==="
  docker exec "$name" cat /tmp/wsm-window-probe.log 2>/dev/null || echo "(not in the container /tmp)"
  echo "=== PROBE LOG FILE (guest /tmp on the volume) ==="
  docker run --rm --pull=never --entrypoint sh --mount "type=volume,src=$vol,dst=/data,readonly" \
    "$img" -ec 'cat /data/root/tmp/wsm-window-probe.log 2>/dev/null || echo "(no /data/root/tmp/wsm-window-probe.log)"'
  echo "=== SWAP COUNTS (global missing/frames lines; --only does not gate them) ==="
  summary "$dir/container.log" | tee "$dir/counts"
  echo "=== INTERPRETATION (wsm-logs/WSM-G3-Window-2026-12-25.md §4) ==="
  cat <<'GUIDE'
Probe window composited and two visibly different frames returned: the session,
composition and display return all work — keep investigating the system login UI.
Probe logs stop before the window number, or the window list is NULL: the session
has no window-server connection — check logind, the session type and the agent.
begin4 without end5: composition starts a swap and never finishes it — check the
compositor thread, the Metal submission and the wait events on one timeline.
end5 without parsedSwapEnd: check the selector-5 input length, the calling process
and the log switches (minimum 0xac; at state length 0x830 the 0x40 offset applies).
parsedSwapEnd with zero panel frames: check active_mask, the desktop surface,
cursor-only frames, event completion, swap_end/present, then on_host, front_lock,
the IDFB send and the JPEG encode.
GUIDE
  docker stop -t 15 "$cid" >/dev/null || { echo "Check container $name" >&2; result=1; }
  exit "$result"
}
trap finish EXIT
trap 'exit 130' INT TERM
docker logs --timestamps -f "$cid" > "$dir/container.log" 2>&1 &
logger_pid=$!
end=$((SECONDS+budget))
last_frames=0
saved=0
while ((SECONDS < end)); do
  [[ $(docker inspect -f '{{.State.Running}}' "$cid") == true ]] || fail "guest stopped. See $dir/container.log"
  kill -0 "$logger_pid" 2>/dev/null || fail "log stream ended. See $dir/container.log"
  s=$(status 2>/dev/null) || s=unavailable
  printf '%s %s\n' "$(date -Is)" "$s" | tee -a "$dir/status.log"
  if ready "$s"; then
    frames=${s##*'"frames":'}
    frames=${frames//[!0-9]/}
    if ((frames != last_frames && saved < 6)); then
      last_frames=$frames
      saved=$((saved+1))
      cp_target="$dir/first.jpg"
      ((saved == 1)) || cp_target="$dir/frame-$frames.jpg"
      if curl --noproxy '*' -fsS --max-time 5 "$url/frame.jpg" -o "$cp_target" &&
         [[ $(od -An -tx1 -N3 "$cp_target" | tr -d ' \n') == ffd8ff ]]; then
        echo "frame #$frames saved: $cp_target"
      else
        rm -f "$cp_target"
        echo "frame #$frames: JPEG fetch failed"
      fi
    fi
  fi
  sleep 5
done
docker top "$cid" -eo pid,comm > "$dir/processes.txt" || true
if grep -Eq 'metal(step|dev|tri|surf|fetch)' "$dir/processes.txt"; then
  echo 'Old G2 test processes detected. Check launchd test jobs before drawing conclusions.'
fi
if ((saved > 0)); then
  echo "observation window ended: $saved frame(s) saved. Inspect them against the probe log."
  exit 0
fi
echo "observation window ended with no panel frame."
exit 2
