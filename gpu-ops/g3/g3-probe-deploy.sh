#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Installs or removes the G3 window-probe job on the MateBook G3 test volume.
# Runs on the MateBook WSL (Ubuntu-24.04). Touches only wsm-macos-data-g3:
# the binary, one probe plist and one key of launchd's cached job database.
# The original volume, the firmware images and launchd.plist.orig are untouched.
#
#   bash g3-probe-deploy.sh                    # install as a LoginWindow agent
#   bash g3-probe-deploy.sh install Aqua       # post-login control session
#   bash g3-probe-deploy.sh install System     # system-domain LaunchDaemon
#   bash g3-probe-deploy.sh install SystemApp  # system domain, POSIXSpawnType=App
#   bash g3-probe-deploy.sh remove             # take the probe back out
#
# The System variant exists because this guest's launchd shows no LoginWindow
# session domain (dumpstate: system + user/0 + user/88, both session =
# Background), so a LoginWindow agent is never loaded; com.apple.loginwindow
# itself is a system-domain LaunchDaemon that renders UI, and the g2 jobs
# prove system-domain RunAtLoad jobs fire here.
#
# Installing one variant replaces any other: exactly one probe registration
# exists at a time. The binary must be staged first (g3-mac-window-probe.sh on
# the Mac, whose output lands on the dev machine's NFS export). Re-run install
# after any fwprep job: re-pruning may drop jobs outside the core list.
set -euo pipefail
umask 077
mode=${1:-install}
session=${2:-LoginWindow}
vol=wsm-macos-data-g3
img=wsm-idroid:gpu-dev
nfs=/mnt/spx-nfs
staged=$nfs/wsm-gpu/window-probe/out/wsm-window-probe
fail() { printf '%s\n' "$*" >&2; exit 1; }
case $mode in install | remove) ;; *) fail 'usage: bash g3-probe-deploy.sh [install|remove] [LoginWindow|Aqua|System]' ;; esac
case $session in LoginWindow | Aqua | System | SystemApp) ;; *) fail "session must be LoginWindow, Aqua, System or SystemApp, got $session" ;; esac
docker volume inspect "$vol" >/dev/null || fail "volume $vol missing"
owners=$(docker ps --filter "volume=$vol" --format '{{.Names}}')
[[ -z $owners ]] || fail "test volume in use by $owners. Stop it first: docker stop NAME."
if [[ $mode == install ]]; then
  if ! mountpoint -q "$nfs" 2>/dev/null; then
    sudo mount -t nfs -o vers=3,nolock \
      192.168.5.102:/home/kanoyami/spx_workspace/20inf_axion/work/hakios26_port/nfs_mac_build \
      "$nfs" || true
  fi
  mountpoint -q "$nfs" || fail "NFS export not mounted at $nfs"
  [[ -f $staged ]] || fail "staged binary missing: $staged (run g3-mac-window-probe.sh on the Mac)"
fi
docker run --rm --pull=never --entrypoint sh \
  -e WSM_MODE="$mode" -e WSM_SESSION="$session" \
  --mount "type=volume,src=$vol,dst=/data" \
  --mount "type=bind,src=$nfs,dst=/nfs,readonly" \
  "$img" -ec '
set -eu
data=/data/root
prog=/usr/libexec/dev-wsm-window-probe
agentdir=$data/System/Library/LaunchAgents
daemondir=$data/System/Library/LaunchDaemons
aplist=$agentdir/dev.wsm.window-probe.plist
dplist=$daemondir/dev.wsm.window-probe.plist
cachedb=$data/System/Library/xpc/launchd.plist
akey=/System/Library/LaunchAgents/dev.wsm.window-probe.plist
dkey=/System/Library/LaunchDaemons/dev.wsm.window-probe.plist
srcbin=/nfs/wsm-gpu/window-probe/out/wsm-window-probe
if [ "$WSM_MODE" = remove ]; then
  rm -f "$aplist" "$dplist" "$data$prog"
  python3 - "$cachedb" <<PY
import plistlib, sys
cache = sys.argv[1]
raw = open(cache, "rb").read()
fmt = plistlib.FMT_BINARY if raw[:8] == b"bplist00" else plistlib.FMT_XML
doc = plistlib.loads(raw, fmt=fmt)
lds = doc.get("LaunchDaemons") or {}
removed = 0
for key in ("/System/Library/LaunchAgents/dev.wsm.window-probe.plist",
            "/System/Library/LaunchDaemons/dev.wsm.window-probe.plist"):
    if key in lds:
        del lds[key]
        removed += 1
if removed:
    with open(cache, "wb") as f:
        plistlib.dump(doc, f, fmt=fmt)
print("cache entries removed:", removed)
PY
  echo "removed: probe plist(s) + cache key(s) + binary"
  exit 0
fi
[ -f "$data/.system-volume" ] && [ -f "$data/private/var/.data-volume" ] || {
  echo "not the initialized G3 root (volume markers missing)" >&2
  exit 1
}
mkdir -p "$agentdir" "$daemondir" "$data/usr/libexec" "$data/g2out"
cp "$srcbin" "$data$prog"
chmod 0755 "$data$prog"
# One registration at a time: drop the other variant first.
case "$WSM_SESSION" in System | SystemApp) keep=$dplist ;; *) keep=$aplist ;; esac
for p in "$aplist" "$dplist"; do
  if [ "$p" != "$keep" ] && [ -f "$p" ]; then rm -f "$p"; fi
done
# Generate the plist and the cache entry from one dict, so they cannot drift.
python3 - "$keep" "$WSM_SESSION" "$cachedb" "$akey" "$dkey" <<PY
import plistlib, sys
target, session, cache, akey, dkey = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]
job = {
    "Label": "dev.wsm.window-probe",
    "ProgramArguments": ["/usr/libexec/dev-wsm-window-probe"],
    "RunAtLoad": True,
    "KeepAlive": False,
    "StandardOutPath": "/g2out/window-probe.out",
    "StandardErrorPath": "/g2out/window-probe.err",
}
if session not in ("System", "SystemApp"):
    job["LimitLoadToSessionType"] = session
if session == "SystemApp":
    # The context of com.apple.loginwindow itself: a system LaunchDaemon
    # whose POSIXSpawnType is App (the plain daemon AppKit init hangs once
    # WindowServer is up; loginwindow completes and connects).
    job["POSIXSpawnType"] = "App"
with open(target, "wb") as f:
    plistlib.dump(job, f, fmt=plistlib.FMT_XML, sort_keys=True)
doc = plistlib.load(open(target, "rb"))
raw = open(cache, "rb").read()
fmt = plistlib.FMT_BINARY if raw[:8] == b"bplist00" else plistlib.FMT_XML
db = plistlib.loads(raw, fmt=fmt)
lds = db.get("LaunchDaemons")
if not isinstance(lds, dict):
    sys.exit("cache has no LaunchDaemons dict: " + cache)
lds.pop(akey, None)
lds.pop(dkey, None)
key = dkey if "/LaunchDaemons/" in target else akey
lds[key] = doc
with open(cache, "wb") as f:
    plistlib.dump(db, f, fmt=fmt)
print("installed variant:", session, "cache key:", key)
PY
chmod 0444 "$keep"
echo "=== VERIFY ==="
ls -la "$data$prog" "$keep"
python3 - "$cachedb" "$akey" "$dkey" <<PY
import plistlib, sys
cache, akey, dkey = sys.argv[1], sys.argv[2], sys.argv[3]
raw = open(cache, "rb").read()
fmt = plistlib.FMT_BINARY if raw[:8] == b"bplist00" else plistlib.FMT_XML
db = plistlib.loads(raw, fmt=fmt)
lds = db.get("LaunchDaemons", {})
job = lds.get(akey) or lds.get(dkey)
print("cache job:", job)
assert job and job.get("RunAtLoad") is True, "RunAtLoad missing from the cache entry"
assert job.get("Label") == "dev.wsm.window-probe", "wrong label in the cache entry"
PY
md5sum "$srcbin" "$data$prog"
echo "PROBE_DEPLOY_DONE session=$WSM_SESSION"
'
