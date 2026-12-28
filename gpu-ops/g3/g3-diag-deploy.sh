#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Registers the one-shot launchd-state diagnostic job on the G3 test volume
# (runs on the MateBook WSL). Like the g2 jobs it is a system-domain
# LaunchDaemon: at 75 s it dumps launchd's whole view (dumpstate, list, the
# probe job, print-disabled, loginwindow/WindowServer services, a kickstart
# attempt, the process table and loginwindow's procinfo) into /g2out, which
# lands on the volume and survives the round. Runs as root (no UserName).
#
#   bash g3-diag-deploy.sh          # install
#   bash g3-diag-deploy.sh remove   # take it out
set -euo pipefail
umask 077
mode=${1:-install}
vol=wsm-macos-data-g3
img=wsm-idroid:gpu-dev
fail() { printf '%s\n' "$*" >&2; exit 1; }
case $mode in install | remove) ;; *) fail 'usage: bash g3-diag-deploy.sh [install|remove]' ;; esac
docker volume inspect "$vol" >/dev/null || fail "volume $vol missing"
owners=$(docker ps --filter "volume=$vol" --format '{{.Names}}')
[[ -z $owners ]] || fail "test volume in use by $owners. Stop it first: docker stop NAME."
docker run --rm --pull=never --entrypoint sh \
  -e WSM_MODE="$mode" \
  --mount "type=volume,src=$vol,dst=/data" \
  "$img" -ec '
set -eu
data=/data/root
agentdir=$data/System/Library/LaunchDaemons
plist=$agentdir/dev.wsm.diag-jobs.plist
cachedb=$data/System/Library/xpc/launchd.plist
cmd="sleep 75;\
{ echo === launchctl dumpstate ===; /bin/launchctl dumpstate; } >/g2out/diag-dumpstate.txt 2>&1;\
{ echo === launchctl list ===; /bin/launchctl list; } >/g2out/diag-list.txt 2>&1;\
{ echo === print system/dev.wsm.window-probe ===; /bin/launchctl print system/dev.wsm.window-probe; } >/g2out/diag-print-probe.txt 2>&1;\
{ echo === print-disabled system ===; /bin/launchctl print-disabled system; } >/g2out/diag-disabled.txt 2>&1;\
{ echo === print system/com.apple.loginwindow ===; /bin/launchctl print system/com.apple.loginwindow; } >/g2out/diag-print-lw.txt 2>&1;\
{ echo === print system/com.apple.WindowServer ===; /bin/launchctl print system/com.apple.WindowServer; } >/g2out/diag-print-ws.txt 2>&1;\
{ echo === kickstart attempt ===; /bin/launchctl kickstart system/dev.wsm.window-probe; echo kickstart-rc=\$?; } >/g2out/diag-kickstart.txt 2>&1;\
{ echo === ps ===; /bin/ps -ax -o pid,ppid,user,comm; } >/g2out/diag-ps.txt 2>&1;\
LPID=\$(/usr/bin/pgrep -x loginwindow 2>/dev/null | head -1);\
{ echo === procinfo loginwindow pid=\$LPID ===; /bin/launchctl procinfo \$LPID; } >/g2out/diag-procinfo-lw.txt 2>&1"
# The plist is XML: a bare & in the command would make it malformed. The cache
# entry (python, no XML) keeps the raw command.
cmd_xml=$(printf "%s" "$cmd" | sed "s/&/\&amp;/g")
if [ "$WSM_MODE" = remove ]; then
  if [ -f "$plist" ]; then rm -f "$plist"; fi
  python3 - "$cachedb" <<PY
import plistlib, sys
cache = sys.argv[1]
key = "/System/Library/LaunchDaemons/dev.wsm.diag-jobs.plist"
raw = open(cache, "rb").read()
fmt = plistlib.FMT_BINARY if raw[:8] == b"bplist00" else plistlib.FMT_XML
doc = plistlib.loads(raw, fmt=fmt)
lds = doc.get("LaunchDaemons") or {}
if key in lds:
    del lds[key]
    with open(cache, "wb") as f:
        plistlib.dump(doc, f, fmt=fmt)
    print("cache entry removed")
else:
    print("cache entry absent")
PY
  echo "removed: diag plist + cache key"
  exit 0
fi
mkdir -p "$agentdir" "$data/g2out"
cat > "$plist" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>Label</key>
	<string>dev.wsm.diag-jobs</string>
	<key>ProgramArguments</key>
	<array>
		<string>/bin/sh</string>
		<string>-c</string>
		<string>$cmd_xml</string>
	</array>
	<key>RunAtLoad</key>
	<true/>
</dict>
</plist>
PL
chmod 0644 "$plist"
python3 - "$cachedb" "$cmd" <<PY
import plistlib, sys
cache = sys.argv[1]
program = sys.argv[2]
key = "/System/Library/LaunchDaemons/dev.wsm.diag-jobs.plist"
job = {
    "Label": "dev.wsm.diag-jobs",
    "ProgramArguments": ["/bin/sh", "-c", program],
    "RunAtLoad": True,
}
raw = open(cache, "rb").read()
fmt = plistlib.FMT_BINARY if raw[:8] == b"bplist00" else plistlib.FMT_XML
doc = plistlib.loads(raw, fmt=fmt)
lds = doc.get("LaunchDaemons")
if not isinstance(lds, dict):
    sys.exit("cache has no LaunchDaemons dict: " + cache)
prev = lds.get(key)
lds[key] = job
with open(cache, "wb") as f:
    plistlib.dump(doc, f, fmt=fmt)
print("cache entry " + ("replaced" if prev is not None else "added"))
PY
echo "=== VERIFY ==="
ls -la "$plist"
python3 - "$cachedb" <<PY
import plistlib, sys
raw = open(sys.argv[1], "rb").read()
fmt = plistlib.FMT_BINARY if raw[:8] == b"bplist00" else plistlib.FMT_XML
doc = plistlib.loads(raw, fmt=fmt)
job = doc.get("LaunchDaemons", {}).get("/System/Library/LaunchDaemons/dev.wsm.diag-jobs.plist")
print("cache job label:", job and job.get("Label"))
assert job and job.get("RunAtLoad") is True, "RunAtLoad missing from the cache entry"
PY
echo "DIAG_DEPLOY_DONE"
'
