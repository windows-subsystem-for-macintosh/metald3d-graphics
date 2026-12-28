# WSM GPU 后端实施方案

2026-12-24　·　MateBook E Go GK-W7X　·　Windows ARM64 / WSL2 / iDroid

**第一项交付是让 macOS 客户端在 MateBook 上完成一次可校验的 Metal 绘制和计算读回。** 建议移植 Linux ARM64 无窗口版 gpu-host，先接 Mesa Lavapipe。等这条链路能把登录窗送到 Viewer，再以同一套测试验收 Adreno。Lavapipe 用 CPU 执行 Vulkan，只承担功能验证和故障对照。

## 1. 现状与证据边界

依据工作区《WSM-实施记录.md》§1、§7、§10、§13、§16–18，截至 23:12。核对了二启截图 ios-relaunch-home.jpg 的 SHA-256 前缀 a7894f6f。工作区没有挂载开发机的 wsm-arm64 工作树，记录里的最后一个改造提交为 798a0814。本次审阅另取上游 b0020f93 做静态核对，未在目标机重跑。

| 环节 | 已有证据 | 尚未证明 |
| --- | --- | --- |
| Windows / WSL | 8cx Gen 3，16 GiB，Windows 22000，Adreno 驱动 30.0.3580.4400。WSL 5.10.16.3、4 KiB 页、约 9.8 GiB 可见内存，未见 /dev/dxg 与 /dev/dri | Windows ARM64 Vulkan ICD 是否可用，是否满足转译器要求 |
| iOS | 首启主屏、点击设置、二启复用卷通过 | iOS 软件画面不能证明 macOS 的 Metal 栈可用 |
| macOS | MacBookAir10,1，27.2.1 / 26B131，已到 launchd。SkyLight 等待 Metal 设备 30 秒后 abort。容器已移除，wsm-macos-data 卷按记录保留 | Mac bundle 是否安装并实际载入、能否建队列和执行命令，均需实测 |
| 显示与输入 | Web 面板和独立 HID 脚本已有基础 | macOS 登录、鼠标、Finder、持久化和硬件加速尚未验收 |

原计划把 GPU 置于桌面之后。应将 **Metal 功能** 提前到登录之前，将 **硬件加速** 保留为独立里程碑。设备记录只能回答部分查询，不能执行命令。现有 iOS 软件合成补丁也不覆盖 macOS。仅凭 SkyLight 报错，不能断定失败发生在 blit，必须从 bundle 开始逐层定位。

## 2. 最小架构和改动范围

| 所在位置 | 复用部分 | 新增或移植部分 |
| --- | --- | --- |
| MacBook / Xcode | scripts/build-gpu.sh 中 bundle-mac 的 package 步骤 | 输出 macOS 通用 bundle、签名与架构清单，构建 macOS 版测试程序和 metallib |
| 客户系统 | Metal、reims-graphics.bundle、RgfxAccelerator、ikernel GPU user client | rootfs 准备后检查并安装匹配的 bundle，记录加载成功与否 |
| 同一个 Linux ARM64 容器 | kernel/gpu_link.h、gpu/host/gpu-host.cpp、共享区、事件、队列及资源管理 | 新增 Linux 构建目标与无窗口显示实现，使用 glibc 版 libreims_vgpu.so 和 reims-vgpu-compile |
| Vulkan | reims-vgpu 调用 metal2vulkan | 初始指定 Lavapipe ICD，保留默认驱动和硬件 ICD 的独立探测模式 |
| 输出 | IOSurface → ikernel → hostlink → IDFB → web-panel.py → 8081 | 先增加帧校验、读回计时，确认是否需要额外复制 |

Linux 侧继续使用 AF_UNIX / SOCK_SEQPACKET。kOpen 借 SCM_RIGHTS 传 region fd，客户进程映射共享区并写入队列。kAttach、门铃、完成事件、跨进程共享事件与 IOSurface 生命周期都保留。即使关闭 surface RAM，命令共享区仍不可缺。Windows TCP 转发无法直接保持这些语义。

## 3. 开发顺序和停止条件

### G0　冻结版本，独立探测设备

1. 在真正的 wsm-arm64 仓库记录 HEAD、工作树差异、基础镜像 digest 与 revision 标签、gpu/sources.lock 和补丁序列摘要。若无法证明镜像内 ikernel 与 host 的协议匹配，就从同一次检出构建 ikernel、fwprep、host、库、编译助手与 bundle。先保持当前固件和卷布局。
2. 本次查阅的上游锁定 reims-vgpu 3b899cbd、metal2vulkan 2d78d33a。实际构建以项目分支为准。保留 iDroid 的协议和渲染补丁，检查 Android 专用改动的条件编译。检查 cargo metadata 中 metal2vulkan 指向相邻的已打补丁目录，避免静默回落到 Git 依赖。
3. 容器中安装 ARM64 Vulkan loader、工具和带 Lavapipe 的 Mesa。按实际 ICD 清单路径选择驱动，host 和编译助手继承同一环境。记录驱动、Mesa、LLVM、扩展、limits、队列族、内存类型、/dev/udmabuf 情况及第一条 runtime 拒绝原因。先运行 Vulkan 计算和离屏绘制，再从 Reims C API 创建 ARM64 无窗口设备。旧发行版包失败时用隔离的新 Mesa 构建做对照。
4. 同轮在 Windows 原生 ARM64 进程枚举 Vulkan 适配器，跑同一批离屏测试。检查 API 版本、buffer device address、timeline semaphore、descriptor indexing、工作组限制、画面格式与实际创建设备结果。以当前补丁版 metal2vulkan 的检查为准。若仅有软件适配器或运行时拒绝，暂停 Windows 桥开发。

**通过条件**　至少一条 Linux 路径能创建 Reims 设备，获得可共享的 region，完成读写验证。vulkaninfo 能列设备只算环境检查。上游 Lavapipe 测试镜像固定的是 x86_64 环境，不能当作本机 ARM64 成功证据。

### G1　移植 host，建立握手

建议增加 scripts/build-gpu-linux.sh、gpu/host/display_headless.hpp、docker/Dockerfile.wsm-gpu 和 docker/wsm-gpu-entrypoint.sh。下列文件名和开关是拟议接口。

- 构建目标为 aarch64-unknown-linux-gnu。复用 host 的控制环和 C ABI，移除 Linux 目标对 libmediandk、libnativewindow、libandroid 的链接。隔离 AImageReader、AHardwareBuffer、rvg_android_set_native_window、Binder、Android 帧提示和驱动 shim。保留独立编译助手，核对动态库、导出符号和 helper 搜索路径。
- 无窗口模式传空 window，初版不使用 --display。没有显示接收端时保持 present() 返回不支持，继续处理事件等待、信号和资源回收。不得伪造已经复制或已释放的结果。
- 单独检查 Host::find_region_file()。若找不到与映射对应的 fd，检查 /proc/self/maps、/proc/self/fd、region 的 inode 和共享映射来源。必要时在 Reims C API 显式导出重复的 fd。匿名私有映射无法由 ikernel 的其他进程共享。
- 在 host 完成 Host::start() 后，用独立探针发送 kHello 并解析合法设备记录，再以 kOpen 验证 fd、mmap 与连接清理。上游会先 bind/listen 再初始化设备，仅等待 socket 文件出现会造成启动竞态。设置有限超时，保留 host stderr。

**通过条件**　DRIVER_READY、kHello、kOpen、region 映射、关闭再连均通过。没有设备时快速失败并退出，禁止回到每 40 秒一次的重启循环。

### G2　独立验证 macOS Metal

从 build/gpu/bundle-mac/reims-graphics.bundle 安装到 /data/root/System/Library/Extensions/，核对 Contents/MacOS/reims-graphics、Info.plist、签名、arm64e / arm64 切片及协议版本。上游 Android 启动器会复制 bundle，Docker 默认入口未做此事。确认目标卷实际内容，已有版本先备份。完整 rootfs 安装或更新之后再做安装检查。

上游 scripts/build-guest.sh 主要面向 iPhoneOS。抽取测试逻辑，使用 macOS SDK 构建相应程序和着色器，在真实 Mac 上保存参考输出，再在同一份 macOS root 下由 ikernel 启动单一测试进程。一次只让一个 ikernel 实例使用该可写 root。

| 顺序 | 试验 | 验收与失败定位 |
| --- | --- | --- |
| 1 | metaldev 和最小 blit | 取得默认设备，创建队列及 buffer，写入已知字节、提交、限时等待完成并逐字节比对。枚举失败先查 bundle 与 kHello |
| 2 | metaltri | 计算结果和离屏三角形指定像素符合参考。失败检查 helper、着色器翻译、队列完成及内存回写 |
| 3 | metalsurf | 同一 IOSurface 连续写两种图案并在另一进程读回，验证共享事件、行跨度、缓存及复用 |
| 4 | metalfetch | 测试附件读取、多个颜色附件和 IOSurface 目标，比较错误像素数。该项比单个三角形更接近 Core Animation |

### G3　登录窗与显示回传

先保留原 macOS 卷，使用独立测试卷或可恢复快照。测试期间关闭容器自动重启，维持现有 WSL 长会话，避免同时运行 iOS。建议首轮用 1280×800、15 Hz，保留 16:10。将几何参数写入 root 同级的 /data/mac-panel，执行匹配版本的 fwprep job -root /data/root 刷新显示覆盖，并给 ikernel 传相同的 --panel。核实系统报告的实际像素尺寸。该刷新率是调试配置，不代表实测帧率。

下面是移植完成后的参数示意，两个进程由入口脚本监管。沿用原入口的 Web 服务与固件检查。先完成 G1 握手再启动第二个进程。

```bash
# 进程一，先做复制模式对照
gpu-host-linux -v --surface-ram 0 /run/wsm/gpu.sock

# 进程二，使用与 /data/mac-panel 相同的几何参数
ikernel --root /data/root --gpu /run/wsm/gpu.sock \
  --panel 1280x800@128 --refresh 15 --panel-port 27042 \
  --log frames /sbin/launchd
```

启动脚本还应核对 Gpu.java 的 macOS 渲染环境，按需对照 CA_DISABLE_COMPUTE_BLUR 等参数，避免直接套用 iOS 专用设置。建议保留 WSM_PROFILE=macos，另加 WSM_GPU=off|lavapipe|vulkan，诊断模式 off 仅用于复现。退出时停止并回收子进程，丢弃过期 socket，保留独立日志。

**关键验证**　在上游 gpu-host 中，无 display 时 present() 拒绝接管显示。kernel/iokit.cpp 的 present() 在未由 host 显示时通知 hostlink，front_lock() 调用 iosurface::cpu_reads()。因此第一版可以测试原有面板链，不必先移植 Android 显示中继。此推断须通过动态像素验证。

| 现象 | 下一项检查 |
| --- | --- |
| SkyLight 仍在 30 秒后退出 | 对照单进程测试与 WindowServer 的 bundle 加载、client、首个失败 selector、队列完成与启动耗时。先找首个分歧 |
| 有 swap 但无 IDFB | 记录 on_host、hostlink::changed、front_lock、面板连接和实际 surface 布局。无窗口时不要把 Android 的 drawn 当作验收条件 |
| 有 IDFB 但持续黑屏、旧帧或错色 | 对比绘制结果、IOSurface、IDFB 三处取样。分别测试 --surface-ram 0 和共享模式，核对等待、回写、bytesPerRow、通道顺序和 RGhA 半浮点格式 |
| 面板始终读不到 GPU 纹理 | 在生产者完成后、释放 surface 前同步复制到独立缓冲，再交给面板线程。若改用 rvg_graphics_device_read_display，先向 Reims 提交有效 present 并验证目标，空显示的截图可能全黑 |
| 桌面出现但操作无响应 | 复核 IDKB / IDKK 和鼠标 IDMD / IDMR，按需启用 IDCU 和处理 IDCB / IDCP。原有触摸反馈不能代替鼠标验证 |

用帧序号、swap 时间和 surface ID 对齐日志。面板慢时只丢过期的已复制预览帧，不能跳过 guest 的完成与释放事件。保留两个以上可识别的动态画面和键鼠触发证据。

## 4. 切换到 Adreno 的决策

| 实测结果 | 实施路径 |
| --- | --- |
| WSL 能获得符合要求的硬件 Vulkan 设备 | 优先保留 Linux host 和本地 IPC，仅替换 ICD。可另建环境试验新版 WSL、/dev/dxg 与 Mesa Dozen，逐层验证 D3D12、Vulkan、Reims、Metal。设备节点出现本身不算通过 |
| WSL 不可用，Windows ARM64 原生 Adreno 通过转译器与离屏测试 | 保留 Linux gpu-host 作为共享内存和 guest 会话的所有者，另做 Windows ARM64 渲染服务原型。先验证单队列、单 buffer 的往返，再决定是否投入完整桥接 |
| 两侧均未通过 | 保留软件路径，列出首个缺失能力与可复现用例。按驱动、运行时或平台层归因。暂缓 Direct3D 12 重写、裸机 Adreno 驱动及 GPU 直通 |

Windows 原型应在可明确描述依赖的命令批次边界传输。按会话代号与资源 ID 管理对象，提交前同步输入数据和引用范围，完成后回传读回数据再通知 guest。跨队列等待、CPU 同步读取、别名和延迟释放必须可观测。首轮使用本机受限通道与显式复制，断连后作废旧会话。若无法可靠枚举共享页依赖，先停止扩展代理，不能直接转发 gpu_link 包或进程指针。

1280×800 的 4 字节像素每帧约 3.91 MiB，15 帧每秒单次全帧复制约 58.6 MiB/s。2560×1600、60 帧时约 937.5 MiB/s，未计读回、格式转换及编码。硬件版优先评估 Windows 本地显示，保留 Web 面板用于调试。

## 5. 交付与回归

- 首个合并单元包含构建清单、Linux host、驱动探针、kHello / kOpen 验证、macOS bundle 安装检查和最小 Metal 读回。不要把桌面首帧作为唯一测试。
- 第二个合并单元覆盖 macOS 启动监管、面板回传、键鼠及持久化。连续三次进入 Finder，文件经停启仍可读，交互 10 分钟且无崩溃。独立记录冷启动与缓存命中后的耗时。
- 第三个合并单元验证硬件 ICD。相同分辨率和 Finder 拖动操作下比较软件与硬件的像素结果、帧间隔中位数和 P95、输入到画面延迟、CPU、内存峰值。采集物理适配器身份与该负载对应的 GPU 引擎活动，排除浏览器自身合成开销。

## 代码索引

静态参照为上游 iDroid b0020f93，实际实施时应按 wsm-arm64 版本重新定位。

- [架构、平台限制和 Metal 测试](https://github.com/tiann/iDroid/blob/b0020f9358e0116c90ffadd4305cf24b28d32db3/gpu/README.md) · [依赖锁](https://github.com/tiann/iDroid/blob/b0020f9358e0116c90ffadd4305cf24b28d32db3/gpu/sources.lock)
- [Mac bundle 与 Android host 构建](https://github.com/tiann/iDroid/blob/b0020f9358e0116c90ffadd4305cf24b28d32db3/scripts/build-gpu.sh#L263-L295) · [Docker 入口](https://github.com/tiann/iDroid/blob/b0020f9358e0116c90ffadd4305cf24b28d32db3/docker/entrypoint.sh)
- [GPU 协议](https://github.com/tiann/iDroid/blob/b0020f9358e0116c90ffadd4305cf24b28d32db3/kernel/gpu_link.h) · [Host 初始化](https://github.com/tiann/iDroid/blob/b0020f9358e0116c90ffadd4305cf24b28d32db3/gpu/host/gpu-host.cpp#L419-L545) · [Host 显示分支](https://github.com/tiann/iDroid/blob/b0020f9358e0116c90ffadd4305cf24b28d32db3/gpu/host/gpu-host.cpp#L3905-L3918)
- [面板读回](https://github.com/tiann/iDroid/blob/b0020f9358e0116c90ffadd4305cf24b28d32db3/kernel/iokit.cpp#L2486-L2508) · [面板通知](https://github.com/tiann/iDroid/blob/b0020f9358e0116c90ffadd4305cf24b28d32db3/kernel/iokit.cpp#L2847-L2919) · [macOS 显示覆盖](https://github.com/tiann/iDroid/blob/b0020f9358e0116c90ffadd4305cf24b28d32db3/tools/fwprep/macos.go#L2174-L2203)
- [Reims C 接口](https://github.com/steelbrain/reims-vgpu/blob/3b899cbdf39314775630789ea9969b660c89e82a/crates/reims-vgpu-c/include/reims_vgpu.h) · [未叠加 iDroid 补丁的 Vulkan 能力检查](https://github.com/steelbrain/metal2vulkan/blob/2d78d33a4aeacb7a25ba39c3d42dea265a008d6a/crates/metal2vulkan-runtime/src/floor.rs) · [Lavapipe 参考环境](https://github.com/steelbrain/metal2vulkan/blob/2d78d33a4aeacb7a25ba39c3d42dea265a008d6a/scripts/lavapipe-image/pin)
