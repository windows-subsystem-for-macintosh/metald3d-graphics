#!/bin/bash
# Patch kernel/gpu.cpp's trap() to take the IOGPU device client as method() does
# (any type but the bundle's own), build ikernel, and report. MateBook WSL.
set -eu
REPO=/home/huawei/wsm/iDroid
python3 - "$REPO/kernel/gpu.cpp" <<'PY'
import sys
p = sys.argv[1]
s = open(p).read()
old = """int32_t trap(uint32_t type, uint32_t index, const uint64_t*) {
  if (!g_present) return kIOReturnUnsupported;
  if ((type & 0xffff) == kIOGPUDeviceClient && index == kIOGPUTrapBackgroundAppRole) return 0;
  return kIOReturnUnsupported;
}"""
new = """int32_t trap(uint32_t type, uint32_t index, const uint64_t*) {
  if (!g_present) return kIOReturnUnsupported;
  // The IOGPU base's device client as method() takes it: any type but the bundle's own
  // is the framework's — macOS 27's IOGPU.framework opens it with 5, iOS 27.2.1's with
  // 1. The background app role's answer must not turn on which.
  if (type != kRgfxClient && index == kIOGPUTrapBackgroundAppRole) return 0;
  return kIOReturnUnsupported;
}"""
n = s.count(old)
if n != 1:
    print("PATCH_COUNT", n)
    sys.exit(1 if n == 0 else 2)
open(p, "w").write(s.replace(old, new))
print("PATCHED")
PY
cd "$REPO"
git diff --stat kernel/gpu.cpp | tail -2
echo "=== CONFIGURE ==="
cmake -S . -B build/wsm-ikernel -G Ninja -DCMAKE_BUILD_TYPE=RelWithDebInfo >/dev/null
echo "=== BUILD ==="
cmake --build build/wsm-ikernel -j8 2>&1 | tail -5
ls -la build/wsm-ikernel/ikernel
echo "=== TRAPFIX_DONE ==="
