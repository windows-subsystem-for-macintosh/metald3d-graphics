#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Builds the G3 window probe on the MacBook (bytedance@192.168.5.225), the same
# flow as the G2 tests: the source is staged on the dev machine's NFS export,
# the build runs here against the macOS SDK, and the signed arm64e binary lands
# back on the export for the MateBook to install into the test volume.
#
#   bash g3-mac-window-probe.sh
#
# Optional: run it once on the Mac desktop (an Aqua session, not over SSH) to
# capture the reference output:  ./wsm-window-probe 2>&1 | tee ref-window-probe.txt
set -euo pipefail
NFS=$HOME/hakios26_nfs/wsm-gpu
SRC=$NFS/window-probe
OUT=$SRC/out
[ -d "$SRC" ] || { echo "staged tree missing at $SRC (is the NFS export mounted?)" >&2; exit 1; }
mkdir -p "$OUT"
cp "$SRC/window-probe.m" "$OUT/"
cd "$OUT"
echo "=== BUILD (arm64e, macOS SDK) ==="
xcrun -sdk macosx clang -arch arm64e -mmacosx-version-min=26.0 -O1 -g -fobjc-arc \
  -framework AppKit -framework CoreGraphics window-probe.m -o wsm-window-probe
codesign -f -s - wsm-window-probe
file wsm-window-probe
ls -la wsm-window-probe
md5 -q wsm-window-probe 2>/dev/null || md5sum wsm-window-probe | cut -d' ' -f1
echo "=== MAC_BUILD_DONE ==="
