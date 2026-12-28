# WSM · d3dmetal-graphics

[English](#english) · [中文](#中文)

---

## English

The **D3DMetal graphics backend** of [WSM (Windows Subsystem for Macintosh)](https://github.com/windows_subsystem_for_macintosh).

An experimental **Metal → Direct3D 12** translation backend. It is not a decompiled or re-implemented D3DMetal.

- Live WSM draws that qualify are routed to the device's D3D12 graphics queue (reference GPU: Qualcomm Adreno, e.g. 8cx Gen 3); draws that do not qualify fall back to Lavapipe software rasterization.
- Shaders are compiled on device with DXC and enabled only after matching software results. The default combination is **balanced + adaptive**.
- The backend also ships a standalone offline translator and a small D3D12 command replayer: the input is a developer's own Metal test library; the output is shaders, a binding manifest, and GPU read-back results. Standalone replay speed is not desktop frame rate.
- Verified on Adreno 8cx Gen 3 (WSL2 ARM64): 23/23 AIR entries of one self-built test library — 5 compute, 6 vertex, 12 fragment entries. That is one library, not a compatibility rate for arbitrary applications.

**Status.** Prototype validated on reference hardware; it does not yet replace macOS Metal.framework, WindowServer, or the full WSM renderer.

**Part of WSM.** Sibling repositories: [x86-core](https://github.com/windows_subsystem_for_macintosh/x86-core) (x86-64 core) · [arm-core](https://github.com/windows_subsystem_for_macintosh/arm-core) (ARM64 core).

## 中文

[WSM（Windows Subsystem for Macintosh）](https://github.com/windows_subsystem_for_macintosh) 的 **D3DMetal 图形后端**。

实验性 **Metal → Direct3D 12** 翻译后端。不是对 D3DMetal 的反编译或逆序重实现。

- 实时 WSM 绘制中符合条件的部分被转到设备的 D3D12 图形队列（参考 GPU：高通 Adreno，如 8cx Gen 3）；不符合条件的绘制回退到 Lavapipe 软件光栅化。
- 着色器在设备上用 DXC 编译，经与软件结果对照后才启用。默认组合为 **balanced + adaptive**。
- 后端另附独立离线翻译器与小型 D3D12 命令回放器：输入为开发者自己的 Metal 测试库；输出为着色器、绑定清单与 GPU 读回结果。独立回放速度不等于桌面帧率。
- 已在 Adreno 8cx Gen 3（WSL2 ARM64）验证：一个自建测试库共 23/23 个 AIR 入口——5 个计算、6 个顶点、12 个片元。这只是这一个测试库，不是对任意应用的兼容率。

**状态。** 已在参考硬件上完成原型验证；尚未替换 macOS Metal.framework、WindowServer 或完整的 WSM 渲染器。

**同属 WSM。** 相关仓库：[x86-core](https://github.com/windows_subsystem_for_macintosh/x86-core)（x86-64 核心）· [arm-core](https://github.com/windows_subsystem_for_macintosh/arm-core)（ARM64 核心）。