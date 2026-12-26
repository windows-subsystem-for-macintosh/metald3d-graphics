# MetalD3D

**Metal AIR → HLSL → DXIL → Direct3D 12**，面向 WSM 的实验后端。不是将 D3DMetal 反编译或逆序调用，也不经过 Vulkan。

这是离线翻译器与小型 D3D12 命令回放器。输入为开发者自己的 Metal 测试库；输出为着色器、绑定清单和 GPU 读回结果。尚未替换 macOS 的 Metal.framework、WindowServer 或 WSM 的完整 Reims 渲染器。不能把独立回放速度当作桌面帧率。

## 已验证

第一阶段在 MateBook E Go 的 WSL2 ARM64 环境中使用 DXCore 枚举硬件，D3D12 适配器报告 **Qualcomm(R) Adreno(TM) 8cx Gen 3**。拒绝软件适配器。G2 测试库含 23 个入口，首版接受 12 个，其余 11 个显式拒绝。两批共 2,048 个整数、四种顶点和颜色来源、替换缓冲、纹理读取、两遍附件回读和圆角混合均通过。测试使用独立的源和目的 RT，不保证任意重叠片元的顺序回读。

[首次硬件记录](evidence/adreno-first.txt) · [逐入口报告](evidence/first-manifest.json) · [来源及许可证](NOTICE.md)

## 复现

### 1. 准备自己的 Metal 测试库

已持有 WSM 的 G2 测试程序时，在其所在机器执行下述第一种方式。也可在有 Metal 编译工具的 Mac 上执行第二种。只把自己的测试库复制到构建机的 build 目录；不同 Xcode 版本的 IR 可能不同。

~~~sh
python3 tools/extract_g2.py /path/to/metaltri build/metaltri.metallib
# 或在 Mac 上：
mkdir -p build
xcrun -sdk macosx metal -c tests/fixtures/metaltri.metal -o build/tri.air
xcrun -sdk macosx metallib build/tri.air -o build/metaltri.metallib
~~~

### 2. 翻译并编译

在仓库根目录，使用 Python 3.10+、llvm-dis-18 和 Windows SDK 的 dxc.exe。

~~~sh
export PYTHONPATH=src
python3 -m metald3d build/metaltri.metallib
METALD3D_TEST_LIBRARY=build/metaltri.metallib python3 -m unittest discover -s tests -v
~~~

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

Windows 可从带 Windows SDK 的 VS Developer Command Prompt 运行 tools\build-windows.cmd，再执行 build\metald3d-replay.exe build\shaders Adreno。默认只选名字含 Adreno 的硬件，第二个参数是可选适配器名片段。

## 设计边界

- 入口与参数来自真实 AIR；回放命令由本仓库的 C++ 测试端创建，不截取其他应用的命令。
- 支持有限直线 SSA、向量重排、算术、定长缓冲与部分 AIR intrinsic。当前实现不是通用 LLVM 解释器。使用固定的测试资源布局，32 位索引，范围由提交端保证。
- 单队列，显式 barrier、fence 与时间戳。现阶段每批同步回读，属于正确性验证，不是性能模型。
- WSM 现有的 Adreno 桌面输出在独立模块中完成，与本仓库的 AIR 回放是两项不同能力。后续接入必须按完整批次判定支持范围，不能把未支持的指令当作成功，也不能直接跨后端使用原始 GPU 指针。

许可证：GPL-3.0-or-later。
