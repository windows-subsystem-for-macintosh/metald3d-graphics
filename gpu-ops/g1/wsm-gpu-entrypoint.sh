#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# WSM GPU entrypoint: the macOS-profile launcher of docker/entrypoint.sh plus the
# Linux ARM64 GPU host. The firmware check, the rootfs preparation and the web
# service are the original entrypoint's; the GPU part supervises the two processes
# of the WSM GPU plan (G1/G3): gpu-host first, its kHello/kOpen handshake verified
# by gpu-link-probe under a finite timeout, and ikernel with --gpu only once that
# passes. Without a device it fails fast and exits, rather than looping.
#
#   WSM_GPU=off        no GPU host; ikernel boots without --gpu (diagnostic: the
#                      SkyLight Metal threshold of the pure-Docker path)
#   WSM_GPU=lavapipe   (default) the Mesa Lavapipe ICD by its manifest path
#   WSM_GPU=vulkan     the loader's default ICD search (any device that answers)
#   WSM_GPU_SOCKET     the host's socket (default /run/wsm/gpu.sock)
#   WSM_HANDSHAKE_TIMEOUT  seconds the kHello/kOpen probe may take (default 120)
#   WSM_PANEL          the panel geometry "WxH@PPI" for the rootfs display override
#                      and ikernel --panel (default: /data/mac-panel if present;
#                      the plan's first round: 1280x800@128)
#   WSM_SURFACE_RAM    the host's surface RAM in MiB (default 0: every surface
#                      copied — the plan's first comparison round)
#   IDROID_REFRESH     the panel's refresh rate in Hz (the plan's first round: 15)
set -euo pipefail

DATA="${IDROID_DATA:-/data}"
# The WSM launcher profile, as docker/entrypoint.sh resolves it.
WSM_PROFILE="${WSM_PROFILE:-}"
case "$WSM_PROFILE" in
  "")
    DEVICE="${IDROID_DEVICE:-iPhone14,7}"
    ;;
  macos)
    if printf '%s' "${IDROID_DEVICE:-}" | grep -qE '^(Mac|MacBook|MacPro|iMac)'; then
      DEVICE="$IDROID_DEVICE"
    else
      DEVICE="MacBookAir10,1"
    fi
    case "$DEVICE" in
      Mac*|MacBook*) ;;
      *) echo "[wsm] FATAL: WSM_PROFILE=macos resolved to non-Mac device '$DEVICE'" >&2; exit 1 ;;
    esac
    ;;
  *)
    echo "[wsm] FATAL: unknown WSM_PROFILE '$WSM_PROFILE' (expected 'macos' or unset)" >&2
    exit 1
    ;;
esac
FW_DIR="$DATA/firmware"
ROOT_DIR="$DATA/root"
PANEL_PORT="${IDROID_PANEL_PORT:-27042}"
WEB_PORT="${IDROID_WEB_PORT:-8080}"
REFRESH="${IDROID_REFRESH:-60}"

echo "[wsm-gpu] profile=${WSM_PROFILE:-ios} device=$DEVICE root=$ROOT_DIR web-port=$WEB_PORT panel-port=$PANEL_PORT refresh=$REFRESH gpu=${WSM_GPU:-lavapipe}"

mkdir -p "$FW_DIR"

# --- firmware check and rootfs preparation: the original entrypoint's ---------------
if [ ! -f "$ROOT_DIR/.system-volume" ] || [ ! -f "$ROOT_DIR/private/var/.data-volume" ]; then
  echo "[idroid] rootfs not initialized in $ROOT_DIR (device=$DEVICE)"
  LOCAL_IPSW="$(find "$FW_DIR" -maxdepth 1 -name '*.ipsw' | head -n 1 || true)"
  KEEP_FLAG=()
  if [ "${IDROID_KEEP_FIRMWARE:-0}" = "1" ]; then
    KEEP_FLAG=(-keep)
  fi
  if [ -n "$LOCAL_IPSW" ]; then
    echo "[idroid] installing from local IPSW: $LOCAL_IPSW"
    fwprep install -local-ipsw -firmware "$FW_DIR" -root "$ROOT_DIR" -ikernel /usr/local/bin/ikernel -device "$DEVICE" "${KEEP_FLAG[@]}" < "$LOCAL_IPSW"
  else
    python3 /opt/idroid/docker/fetch-firmware.py --device "$DEVICE" --out "$FW_DIR"
    echo "[idroid] preparing iOS rootfs with fwprep install..."
    fwprep install -firmware "$FW_DIR" -root "$ROOT_DIR" -ikernel /usr/local/bin/ikernel -device "$DEVICE" "${KEEP_FLAG[@]}"
  fi
fi

# --- optional guest components: the original entrypoint's ---------------------------
REFRESH_JOBS=0
if [ -f /opt/idroid/guest/idroid-dns ]; then
  mkdir -p "$ROOT_DIR/usr/libexec"
  cp -f /opt/idroid/guest/idroid-dns "$ROOT_DIR/usr/libexec/idroid-dns"
  chmod 755 "$ROOT_DIR/usr/libexec/idroid-dns"
  REFRESH_JOBS=1
fi
if [ -f /opt/idroid/guest/idroid-installd ]; then
  mkdir -p "$ROOT_DIR/usr/libexec"
  cp -f /opt/idroid/guest/idroid-installd "$ROOT_DIR/usr/libexec/idroid-installd"
  chmod 755 "$ROOT_DIR/usr/libexec/idroid-installd"
  REFRESH_JOBS=1
fi
if [ -f /opt/idroid/guest/iDroidAudio.driver/iDroidAudio ] && [ -f /opt/idroid/guest/iDroidAudio.driver/Info.plist ]; then
  HAL_DIR="$ROOT_DIR/Library/Audio/Plug-Ins/HAL/iDroidAudio.driver"
  mkdir -p "$HAL_DIR"
  cp -f /opt/idroid/guest/iDroidAudio.driver/iDroidAudio "$HAL_DIR/iDroidAudio"
  cp -f /opt/idroid/guest/iDroidAudio.driver/Info.plist "$HAL_DIR/Info.plist"
  chmod 755 "$HAL_DIR/iDroidAudio"
  chmod 644 "$HAL_DIR/Info.plist"
fi
if [ "$REFRESH_JOBS" = "1" ]; then
  fwprep job -root "$ROOT_DIR" >/dev/null || true
fi

# --- the panel geometry (G3): /data/mac-panel beside the root, "WxH@PPI", what
# fwprep's macDisplayPanel reads for the rootfs display override. The override is
# refreshed only when the geometry changes.
MAC_PANEL="${WSM_PANEL:-}"
PANEL_FILE="$DATA/mac-panel"
if [ -z "$MAC_PANEL" ] && [ -f "$PANEL_FILE" ]; then
  MAC_PANEL="$(tr -d ' \t\n' < "$PANEL_FILE" 2>/dev/null || true)"
fi
if [ -n "$MAC_PANEL" ]; then
  printf '%s\n' "$MAC_PANEL" > "$PANEL_FILE"
  APPLIED="$DATA/.mac-panel-applied"
  if [ "$(cat "$APPLIED" 2>/dev/null || true)" != "$MAC_PANEL" ]; then
    echo "[wsm-gpu] mac-panel $MAC_PANEL: refreshing the rootfs display override"
    fwprep job -root "$ROOT_DIR" >/dev/null 2>&1 || echo "[wsm-gpu] warning: fwprep job failed; the override may be stale" >&2
    printf '%s\n' "$MAC_PANEL" > "$APPLIED"
  fi
fi

# --- the web service: the original entrypoint's -------------------------------------
if [ "$WEB_PORT" != "0" ]; then
  python3 /opt/idroid/docker/web-panel.py \
    --panel-host 127.0.0.1 \
    --panel-port "$PANEL_PORT" \
    --listen-host 0.0.0.0 \
    --listen-port "$WEB_PORT" &
fi

# --- the GPU host (G1/G3): one process first, the handshake verified, then the
# second. Without a device this fails fast and exits.
GPU_MODE="${WSM_GPU:-lavapipe}"
GPU_SOCKET="${WSM_GPU_SOCKET:-/run/wsm/gpu.sock}"
GPU_HOST=/opt/idroid/gpu/bin/gpu-host
GPU_PROBE=/opt/idroid/gpu/bin/gpu-link-probe
IKERNEL_ARGS=()
case "$GPU_MODE" in
  off)
    ;;
  lavapipe)
    export VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/lvp_icd.json
    ;;
  vulkan)
    ;;
  *)
    echo "[wsm-gpu] FATAL: unknown WSM_GPU '$GPU_MODE' (off, lavapipe, vulkan)" >&2
    exit 1
    ;;
esac
if [ "$GPU_MODE" != off ]; then
  [ -x "$GPU_HOST" ] && [ -x "$GPU_PROBE" ] || { echo "[wsm-gpu] FATAL: the GPU parts are missing from this image" >&2; exit 1; }
  mkdir -p "$(dirname "$GPU_SOCKET")"
  rm -f "$GPU_SOCKET"
  echo "[wsm-gpu] starting gpu-host: -v --surface-ram ${WSM_SURFACE_RAM:-0} $GPU_SOCKET"
  "$GPU_HOST" -v --surface-ram "${WSM_SURFACE_RAM:-0}" "$GPU_SOCKET" &
  GPU_HOST_PID=$!
  # Wait, finite, for the host to create its socket — loading the library takes seconds
  # on a cold cache — then the G1 handshake: kHello and kOpen, the region mapped and
  # read, the connection cleaned up. ikernel starts only once it passes.
  SOCKET_WAIT=0
  while [ ! -S "$GPU_SOCKET" ] && [ "$SOCKET_WAIT" -lt 60 ]; do
    sleep 1
    SOCKET_WAIT=$((SOCKET_WAIT + 1))
  done
  if [ ! -S "$GPU_SOCKET" ]; then
    echo "[wsm-gpu] FATAL: gpu-host created no $GPU_SOCKET within 60s; the host's log is above" >&2
    kill "$GPU_HOST_PID" 2>/dev/null || true
    wait "$GPU_HOST_PID" 2>/dev/null || true
    exit 1
  fi
  if ! timeout "${WSM_HANDSHAKE_TIMEOUT:-120}" "$GPU_PROBE" "$GPU_SOCKET"; then
    echo "[wsm-gpu] FATAL: the GPU link handshake failed; the host's log is above" >&2
    kill "$GPU_HOST_PID" 2>/dev/null || true
    wait "$GPU_HOST_PID" 2>/dev/null || true
    exit 1
  fi
  echo "[wsm-gpu] the GPU link handshake passed"
  IKERNEL_ARGS+=(--gpu "$GPU_SOCKET")
  if [ -n "$MAC_PANEL" ]; then
    IKERNEL_ARGS+=(--panel "$MAC_PANEL")
  fi
  # tini -g takes the signal to the group: gpu-host dies with the entrypoint.
fi

if [ "$#" -gt 0 ]; then
  exec ikernel --root "$ROOT_DIR" --panel-port "$PANEL_PORT" --refresh "$REFRESH" "${IKERNEL_ARGS[@]}" "$@"
fi

# shellcheck disable=SC2086
exec ikernel --root "$ROOT_DIR" --panel-port "$PANEL_PORT" --refresh "$REFRESH" "${IKERNEL_ARGS[@]}" ${IDROID_ARGS:-} /sbin/launchd