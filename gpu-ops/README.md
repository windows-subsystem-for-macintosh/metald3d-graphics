# gpu-ops

The GPU bring-up and verification toolkit of [WSM](https://github.com/windows-subsystem-for-macintosh): generation-based experiments `g0`–`g10` on ARM64 Windows / WSL2 with Qualcomm Adreno.

[English](#english) · [中文](#中文)

---

## English

Contents:

- Probe and launcher scripts (`*.sh`, `*.ps1`, `*.cjs`, `*.c`): self-contained bring-up, probe, deploy and diagnostic scripts, run on or against the target device. `compute_probe.c` with `compute.add.comp` is the compute probe; compile it with the device toolchain (DXC / LLVM) and run it on the target.
- `g0`–`g10` directories: one per experiment generation (image bring-up, Vulkan/D3D12 probes, deployment retries, receipts of runs).
- `g3/v15`–`g3/v26`: historical per-version experiment harnesses (autologin, builders, IPC/fs/frames scripts and patches), kept as provenance. `install.py` in [arm-core](https://github.com/windows-subsystem-for-macintosh/arm-core) imports `gpu-ops/g3/v26/launch_wsl.py` — keep that path intact.
- Run receipts (`receipts/`: csv/json/txt outputs) are regenerable by re-running probes and are not tracked.

**Reproduce.** Each probe script is self-contained; run it on the target device (ARM64 Windows or WSL2) following the usage comments in its header. Device evidence is recorded in the repository's `evidence/` directory and in [metald3d-graphics](https://github.com/windows-subsystem-for-macintosh/metald3d-graphics).

**Part of WSM.** This directory lives in [metald3d-graphics](https://github.com/windows-subsystem-for-macintosh/metald3d-graphics) because it validates that backend's hardware path.

## 中文

WSM 的 GPU 启动与验证工具集：ARM64 Windows / WSL2 + 高通 Adreno 上的分代实验 `g0`–`g10`。

内容：

- 探测与启动脚本（`*.sh`、`*.ps1`、`*.cjs`、`*.c`）：自包含的启动、探测、部署与诊断脚本，在目标机上或针对目标机运行。`compute_probe.c` 配合 `compute.add.comp` 为计算探测；用设备工具链（DXC / LLVM）编译后在目标机运行。
- `g0`–`g10` 目录：每代实验一个目录（镜像启动、Vulkan/D3D12 探测、部署重试、运行回执）。
- `g3/v15`–`g3/v26`：历史分版本实验工装（自动登录、构建器、IPC/fs/frames 脚本与补丁），作为存证保留。[arm-core](https://github.com/windows-subsystem-for-macintosh/arm-core) 的 `install.py` 引用 `gpu-ops/g3/v26/launch_wsl.py`——请保持该路径完整。
- 运行回执（`receipts/`：csv/json/txt 输出）可由重跑探测再生，不作跟踪。

**复现。** 各探测脚本自包含；按其头部用法注释在目标机（ARM64 Windows 或 WSL2）上运行。实机证据见本仓 `evidence/` 与 [metald3d-graphics](https://github.com/windows-subsystem-for-macintosh/metald3d-graphics)。

**同属 WSM。** 本目录位于 [metald3d-graphics](https://github.com/windows-subsystem-for-macintosh/metald3d-graphics)，因为验证的是该后端的硬件路径。