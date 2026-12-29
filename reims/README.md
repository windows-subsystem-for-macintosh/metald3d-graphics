# Native Reims D3D12 / 原生后端

This is the only live backend under development. It supports shared-buffer
blits on a prepared Tahoe x86-64 guest, not desktop boot. The host has no
Vulkan/Mesa dependency, and does not fall back to software. See the
[roadmap](../docs/WSM.md) for the next milestones.

## 1. Build and test the command decoder

Run from the repository root on Linux with Bash, GNU tar, patch, sha256sum,
and Rust 1.98.1 or newer (tested with nightly). Use the upstream
[Reims source archive](https://codeload.github.com/steelbrain/reims-vgpu/tar.gz/3b899cbdf39314775630789ea9969b660c89e82a).
The build verifies its digest, extracts only the wire-v3 device crate and
applies [the wire patch](wire-v3.patch) under the ignored build directory.
No guest, GPU, Metal compiler or Vulkan SDK is needed for this step.

~~~sh
export REIMS_ARCHIVE=/path/to/reims-vgpu.tar.gz
bash reims/build.sh --test
~~~

The workspace refers to the extracted graphics crate. Run this step before
using Cargo directly. Four tests cover object ownership, byte ranges, malformed
or unsupported operations, fence order and write-back after grant revocation.

## 2. Build the hardware host on WSL2

Use an existing WSM development environment. This repository does not install
a guest OS. The native host needs a hardware D3D12 adapter, /dev/dxg, the WSL
DXCore/D3D12 libraries, clang++, clang-18, ld64.lld-18, Python 3 and DirectX-Headers.
For non-system headers set DX_INCLUDE to the directory containing directx/ and wsl/,
or DX_HEADERS_DEB to a local DirectX-Headers package.

~~~sh
export WSM_TAHOE_ROOT=/path/to/your/prepared-tahoe
bash reims/build.sh
python3 -B reims/tahoe.py --metal-check
python3 -B reims/tahoe.py --metal-copy-check
~~~

Required layout under WSM_TAHOE_ROOT:

- gpu-host-x64/ (override with WSM_GPU_HOST): reims-vgpu.tar.gz if REIMS_ARCHIVE
  is unset, include/ with the matching wire-v3, Reims C ABI, kext and GPU link
  headers, and the iDroid host sources. The tested gpu-host.base.cpp is the
  unmodified headless-capable gpu/host/gpu-host.cpp (SHA-256
  6fd96963026032851dfccdb133110bc43d6b901c2b280f1cf907cf87cc4ac8bc);
  its companion headers live under src/host/. The compiled host uses the
  repository's [headless display](../gpu-ops/g1/display_headless.hpp), not Compose.
  If the prepared Cargo vendor cache is available, the build uses it offline.
- md-x64/kernel-build/ikernel, guest/run/ and guest/root/ with Tahoe 25G83, the
  x86-64 wire-v3 reims-graphics.bundle and /usr/local/bin/wsm-metal
  ([original fill client source](tests/fill.c)). Use an unprivileged WSL user
  with user namespaces enabled. Do not run another session on this guest.

After building in the same checkout, Windows can run the two probes with
`WSM-MetalD3D.cmd --check` in Ubuntu-24.04. Set WSM_TAHOE_ROOT to the Linux path
in that terminal. The launcher does not open a desktop or try an older backend.

## 3. Acceptance / 验收

- **填充**：原客体程序通过 Metal.framework 创建设备、队列和共享缓冲区，填充 4096 字节为 0x5a，
  等待完成并逐字节检查。宿主必须记录 ClearUnorderedAccessViewUint 和已完成的 fence 1。
- **非对齐复制**：[第二个客户端](tests/metal.c)只在本次私有挂载命名空间中替换探针。
  它填充 1003 字节，再将源偏移 5 开始的 3073 字节复制到目标偏移 63。校验源和目标的全部
  8192 字节，包含范围外数据；宿主还须记录 CopyBufferRegion 和已完成的 fence 2。
- **后端**：[探针](tahoe.py)检查宿主进程实际映射的库、指令记录、栅栏和命令缓冲区完成状态。
  在 GeForce GTX 1060 上两项均已通过。客体驱动可能显示 AMD 前缀；以 DXCore 物理适配器为准。

[Reims Host](crates/reims-vgpu-d3d12/src/lib.rs) 负责对象生命周期、命令校验和授权回写。
[执行器](crates/reims-vgpu-d3d12/native.cpp) 只实现当前无窗口 gpu-host 所用的 C ABI 子集。
每次操作同步提交、等待和读回，单缓冲区上限 256 MiB，不代表已实现 GPU 常驻或完整 Metal 支持。
