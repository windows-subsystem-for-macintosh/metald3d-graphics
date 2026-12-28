#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
set -eo pipefail
cd "$(dirname "$0")"
ulimit -c 0
unset DISPLAY WAYLAND_DISPLAY
export LD_LIBRARY_PATH="/usr/lib/wsl/lib:$PWD:${LD_LIBRARY_PATH:-}"
export VK_DRIVER_FILES="$PWD/dzn.json"
export VK_ICD_FILENAMES="$VK_DRIVER_FILES"
export XDG_RUNTIME_DIR="$PWD/run"
mkdir -p "$XDG_RUNTIME_DIR";chmod 700 "$XDG_RUNTIME_DIR"
printf '{"file_format_version":"1.0.0","ICD":{"library_path":"%s/libvulkan_dzn.so","api_version":"1.1.0"}}\n' "$PWD" > dzn.json
if [ "$#" -gt 0 ];then exec "$@";fi
ldd libvulkan_dzn.so
timeout -k 2 25 vulkaninfo --summary
