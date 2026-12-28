#!/bin/bash
# Commit the trap fix in the iDroid checkout and bake the fixed ikernel into the
# image chain (gpu-dev retagged, the old one kept as gpu-dev-prev1). MateBook WSL.
set -eu
REPO=/home/huawei/wsm/iDroid
cd "$REPO"
git add kernel/gpu.cpp
git -c user.name="WSM agent" -c user.email="wsm@local" commit -F - <<'MSG'
wsm: the background app role's trap takes the device client as method() does

macOS 27's IOGPU.framework opens the RgfxAccelerator device client with type 5
(the guest's IOServiceOpen logs show it), where iOS 27.2.1's opens it with
1 | options << 16. The kernel's trap() gated the background app role's trap 13
on the low type being 1, so on the macOS guest the trap fell through to
kIOReturnUnsupported, supportsBackgroundAppRole answered NO, and metaldev
exited 2 (background app role unavailable) with a fully working device.
method() already takes any type but the bundle's own as the framework's device
client; trap() now does the same. metaldev exits 0 in the guest.
MSG
git log --oneline -2
echo "=== NEW IMAGE LAYER ==="
CTX=/tmp/wsm-ikernel-fix
rm -rf "$CTX"
mkdir -p "$CTX"
cp "$REPO/build/wsm-ikernel/ikernel" "$CTX/ikernel"
cat > "$CTX/Dockerfile" <<'EOF'
FROM wsm-idroid:gpu-dev
COPY ikernel /usr/local/bin/ikernel
RUN chmod 755 /usr/local/bin/ikernel
EOF
docker build --platform linux/arm64 -t wsm-idroid:gpu-dev-fixed "$CTX" >/dev/null
docker tag wsm-idroid:gpu-dev wsm-idroid:gpu-dev-prev1
docker tag wsm-idroid:gpu-dev-fixed wsm-idroid:gpu-dev
docker images | grep wsm-idroid
echo "=== PERSIST_DONE ==="
