# MetalD3D

The Metal → Direct3D 12 graphics backend of [WSM (Windows Subsystem for Macintosh)](https://github.com/windows-subsystem-for-macintosh).

[English](#english) · [中文](#中文)

---

## English

**MetalD3D** is the experimental **Metal → Direct3D 12** translation backend of WSM. It is not a decompiled or re-implemented D3DMetal.

- Live WSM draws that qualify are routed to the device's D3D12 graphics queue (reference GPU: Qualcomm Adreno, e.g. 8cx Gen 3); draws that do not qualify fall back to Lavapipe software rasterization.
- Shaders are compiled on device with DXC and enabled only after matching software results. The default combination is **balanced + adaptive**.
- The repository also ships a standalone offline translator and a small D3D12 command replayer: the input is a developer's own Metal test library; the output is shaders, a binding manifest, and GPU read-back results. Standalone replay speed is not desktop frame rate.
- Verified on Adreno 8cx Gen 3 (WSL2 ARM64): 23/23 AIR entries of one self-built test library — 5 compute, 6 vertex, 12 fragment entries. That is one library, not a compatibility rate for arbitrary applications.

Live path: [WSM interface and limits](docs/WSM.md) · [queue implementation](runtime/wsm/backend.cpp) · [shader compilation](src/metald3d/wsm/compile.py). Device evidence: [evidence/](evidence/).

**Reproduce.** The repository ships a public Metal fixture ([tests/fixtures/metaltri.metal](tests/fixtures/metaltri.metal)): compile it with Xcode's `metal` and `metallib`, translate it with `python3 -m metald3d`, and replay it on any Adreno D3D12 device (ARM64 WSL, Windows ARM64, or Windows x64). Full commands: the 复现 section below and [docs/WSM.md](docs/WSM.md).

**Status.** Prototype validated on reference hardware; it does not yet replace macOS Metal.framework, WindowServer, or the full WSM renderer.

**Part of WSM.** Sibling repositories: [x86-core](https://github.com/windows-subsystem-for-macintosh/x86-core) (x86-64 core) · [arm-core](https://github.com/windows-subsystem-for-macintosh/arm-core) (ARM64 core).

## 中文

**Metal → Direct3D 12**，面向 WSM 的实验图形后端。不是将 D3DMetal 反编译或逆序调用。

## WSM 实时绘制

在已安装 WSM 发行版的机器上运行仓库根目录的 **WSM-MetalD3D.cmd**。实时路径保留 Reims、metal2vulkan 和 Vulkan 命令前端，将符合条件的真实 Metal 绘制转到 Adreno 的 D3D12 图形队列。GPU 完成后把结果写回客体渲染目标，跳过相应的软件光栅化。未覆盖的绘制继续走 Lavapipe。新着色器可在目标设备（参考机 MateBook E Go）上按需编译，经软件结果对照再启用。

[实时接入、运行、复现与限制](docs/WSM.md) · [队列实现](runtime/wsm/backend.cpp) · [着色器编译](src/metald3d/wsm/compile.py)

当前 WSM 安装的默认组合是 **balanced + adaptive**。同一次提交可串联多段绘制，并在确认输入完全相同时重用已完成的小图层。查看器里的“已绘制”只统计硬件真实完成并回写的绘制，另计软件和图层复用。默认仍由 CPU 编码传图，以便分辨绘制和显示环节的收益。

运行仓库根目录的 `WSM-MetalD3D.cmd --demo`，从宿主查看器打开客体 Safari。在 **客体** 访问 http://127.0.0.1:8789/ 即可复测动态光照。也可单独查看三份离线测试页：[滚动](examples/scroll.html) · [三角形与像素读回](examples/triangle.html) · [多光源动画](examples/light-field.html)。仅在宿主浏览这些文件并不能证明 WSM 加速。

## 独立 AIR 回放（不依赖 Vulkan）

仓库还提供离线翻译器与小型 D3D12 命令回放器。输入为开发者自己的 Metal 测试库；输出为着色器、绑定清单和 GPU 读回结果。尚未替换 macOS 的 Metal.framework、WindowServer 或 WSM 的完整 Reims 渲染器。不能把独立回放速度当作桌面帧率。

### 回放已验证

在 MateBook E Go 的 WSL2 ARM64 环境中用 DXCore 选择 **Qualcomm(R) Adreno(TM) 8cx Gen 3**，禁用软件回退。项目自编译的 G2 测试库共 **23 个 AIR 入口：5 个计算、6 个顶点、12 个片元**。均已由 DXC 编译，并参与 Adreno 实机回放。初版支持 12 个，第二版增加了平铺几何、纹理写入、线性/点采样、三附件、半精度和多重采样等路径。

| 实测 | 判据 |
|---|---|
| 计算 | 两批 1,024 个整数，含溢出测试。首批第 1000 项为 3000022。 |
| 光栅 | 四个顶点/颜色来源组合，加一组更换顶点和颜色缓冲；每组排除边线后检查 4,032 个像素。 |
| 纹理 / 混合 | 256×256 三项纹理/字节检查，二维纹理对、附件回读、圆角混合与平铺绘制。 |
| 多目标 | 两个 RGBA16F 和一个 R32F，四个 pass，每个 pass 核对 12,288 个附件像素。 |
| 4× MSAA | 顶点属性、逐样本着色与 resolve，BGRA 读回 (96, 57, 13, 255)。 |

[WSL ARM64 实机记录](evidence/adreno.txt) · [Windows ARM64 原生记录](evidence/adreno-windows-arm64.txt) · [Windows x64 实机记录](evidence/adreno-windows-x64.txt) · [入口与绑定](evidence/manifest.json) · [DXIL 指纹](evidence/dxc.txt) · [第一阶段](evidence/adreno-first.txt) · [WSM 接口与边界](docs/WSM.md) · [来源](NOTICE.md)

**23/23 只是这一个测试库**，不是对其他应用的兼容率。纹理试验使用 RGBA32F 而非 XR10 编码；多附件用独立纹理和明确 pass 边界，并非任意 memoryless、同一 draw 内读写或重叠图元。并未验证所有上游测试模式。GPU 时间戳仅覆盖命令执行范围，不包含编译、资源建立和登录。

## 复现

### 1. 准备 Metal 测试库

仓库自带公开测试源 tests/fixtures/metaltri.metal（GPL-3.0-or-later，见 NOTICE.md）。在任何带 Metal 工具链的 Mac 上编译：

~~~sh
mkdir -p build
xcrun -sdk macosx metal -c tests/fixtures/metaltri.metal -o build/tri.air
xcrun -sdk macosx metallib build/tri.air -o build/metaltri.metallib
~~~

也可改用自己的 Metal 测试库（不同 Xcode 版本的 IR 可能不同；只把自己的测试库复制到 build 目录）：

~~~sh
python3 tools/extract_g2.py /path/to/your.metallib build/metaltri.metallib
~~~

### 2. 翻译并编译

在仓库根目录，使用 Python 3.10+、llvm-dis-18 和 Windows SDK 的 dxc.exe。

~~~sh
export PYTHONPATH=src
python3 -m metald3d build/metaltri.metallib
METALD3D_TEST_LIBRARY=build/metaltri.metallib python3 -m unittest discover -s tests -v
~~~

支持 Python 标准库离线校验已有的记录：运行 python3 tools/check_evidence.py。加 --artifacts build/shaders 可核对相同工具链和同一份输入产生的逐文件哈希，其他编译器版本不一定逐字节相同。

程序按 MTLB 函数表选择 AIR bitcode，核对长度、散列和 stage，解析 LLVM 指令与参数元数据。默认批量模式下允许部分通过，必须检查 build/shaders/manifest.json 的 refused。指定 --entry 时该入口无法翻译会返回非零。只为**可信的本地开发测试库**设计，不把它当作任意二进制解析服务。

~~~powershell
.\tools\compile.ps1
~~~

### 3. 在目标机执行

将源码和 build/shaders 内有效的 DXIL 复制到同一棵工作目录。ARM64 WSL 要求 /dev/dxg、/usr/lib/wsl/lib、CMake 3.22+、C++17 和 DirectX-Headers（Ubuntu 的 directx-headers-dev）。可用 CMAKE_PREFIX_PATH 指向独立展开的包目录。

~~~sh
cmake -S . -B build/wsl -DCMAKE_BUILD_TYPE=Release
cmake --build build/wsl --parallel 4
build/wsl/metald3d-replay build/shaders Adreno
~~~

同一台 MateBook 上的 **Windows ARM64 原生**、Windows x64（仿真）和 WSL ARM64（原生）三种构建均通过回放。三者使用同一份 DXIL，校验脚本比较除计时外的输出。默认只选名字含 Adreno 的硬件，第二个参数是可选适配器名片段。

**Windows ARM64**：在 Visual Studio Developer PowerShell 中，安装 LLVM/Clang、MSVC ARM64 运行库和 Windows SDK 后执行：

~~~powershell
.\tools\build-arm64.ps1
.\build\arm64\metald3d-replay.exe build\shaders Adreno
~~~

此处用 clang-cl 19.1.5、MSVC 14.44.35207 头文件、ARM64 静态库和 SDK 10.0.26100.0 交叉编译（工具链版本为验证时记录）。可通过 -VCTools、-Arm64Lib、-LLVM、-SDK、-Version 指定相应位置或版本。目标是 PE32+ ARM64 (0xAA64)，不依赖 x64 仿真或 Vulkan。不要把 GPU 时间戳作为 CPU 端架构性能对比。

Windows x64 也可从 x64 VS Developer Command Prompt 运行 tools\build-windows.cmd，再执行 build\metald3d-replay.exe build\shaders Adreno。

## 独立回放的设计边界

- 入口与参数来自真实 AIR；回放命令由本仓库的 C++ 测试端创建，不截取其他应用的命令。
- 支持有限直线 SSA、向量重排、算术、定长缓冲与部分 AIR intrinsic。当前实现不是通用 LLVM 解释器。使用固定的测试资源布局，32 位索引，范围由提交端保证。
- 单队列，显式 barrier、fence 与时间戳。现阶段每批同步回读，属于正确性验证，不是性能模型。
- WSM 现有的 Adreno 桌面输出在独立模块中完成，与本仓库的 AIR 回放是两项不同能力。实时接入按绘制和同步边界判定支持范围，不能把未支持的指令当作成功，也不能直接跨后端使用原始 GPU 指针。

许可证：GPL-3.0-or-later。

## Windows 免编译回放包

MateBook E Go 优先选 Windows ARM64 版本。拿到本项目生成的 Windows ZIP 时，先完整解压，双击 **Run-Adreno.cmd**。终端调用可用 `Run-Adreno.cmd --batch`（不暂停）。预期末行含 `PASS submissions=23` 且退出码为 0。设备必须有匹配的 Adreno D3D12 硬件；不会安装驱动、开启 WSM 或更改默认图形设置。包内包含构建时的 Git 版本、GPL 源码、HLSL、DXIL 和 SHA256SUMS.txt。哈希用于检查文件一致性，不是厂商签名。

维护者可在干净的 Git 仓库完成上面的参考库编译及对应平台构建后，运行：

~~~sh
python3 tools/package_replay.py --arch arm64 build/MetalD3D-win-arm64.zip
python3 tools/package_replay.py --arch x64 build/MetalD3D-win-x64.zip
~~~

仅接受与已验证参考清单及着色器指纹相同的构建。打包器校验 PE 架构而非编译来源，请只打包自己从相应提交构建并已实测的可执行文件。
