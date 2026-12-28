#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Stages the GPU image context and builds it (run on the arm64 Linux host, after
# scripts/build-gpu-linux.sh): the repo's .dockerignore excludes build/, so the
# image is built from a staging directory holding only what it takes.
#   scripts/build-wsm-gpu-image.sh [tag]     (default wsm-idroid:gpu-dev)
set -eu
REPO=$(cd "$(dirname "$0")/.." && pwd)
TAG=${1:-wsm-idroid:gpu-dev}
CTX=$REPO/build/wsm-gpu-context
GPU=$REPO/build/gpu
for f in "$GPU/dist/lib/libreims_vgpu.so" "$GPU/dist/bin/reims-vgpu-compile" \
         "$GPU/host/bin/gpu-host" "$GPU/host/bin/gpu-link-probe" "$GPU/dist/LICENSES.txt" \
         "$REPO/docker/wsm-gpu-entrypoint.sh" "$REPO/docker/Dockerfile.wsm-gpu"; do
  [ -s "$f" ] || { echo "build-wsm-gpu-image.sh: missing $f (run scripts/build-gpu-linux.sh first)" >&2; exit 1; }
done
rm -rf "$CTX"
mkdir -p "$CTX/gpu/lib" "$CTX/gpu/bin" "$CTX/docker"
cp "$GPU/dist/lib/libreims_vgpu.so" "$CTX/gpu/lib/"
cp "$GPU/dist/bin/reims-vgpu-compile" "$GPU/host/bin/gpu-host" "$GPU/host/bin/gpu-link-probe" "$CTX/gpu/bin/"
cp "$GPU/dist/LICENSES.txt" "$CTX/gpu/"
cp "$REPO/docker/wsm-gpu-entrypoint.sh" "$REPO/docker/Dockerfile.wsm-gpu" "$CTX/docker/"
docker build --platform linux/arm64 -f "$CTX/docker/Dockerfile.wsm-gpu" -t "$TAG" "$CTX"
echo "built $TAG"