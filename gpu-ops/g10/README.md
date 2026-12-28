# WSM Window G10 · MateBook 本机 ARM64 接收端

**在已配置的开发机 D:\WSM** 运行 WSM-MateBook-120.cmd。它用原有隔离环境启动 120 Hz 目标节拍的 WSM，保留开发机控制台（上限 30 分钟），不会修改 Windows 显示设置。在本机运行页面测试可加 --demo。

**在 MateBook 的交互式 Windows 桌面** 完整解压本包，双击 Open-MateBook.cmd 以窗口方式显示，或 Open-MateBook-Fullscreen.cmd 无边框全屏。支持按 F11、Alt+Enter 切换，Alt+拖动移窗，Alt+F4 关闭。Ctrl 映射为 macOS 的 Command。退出独立客户端不会关闭 WSM；请在开发机启动终端按 Ctrl+C 等待校验结束。

本机 ARM64 客户端使用 127.0.0.1:8081 和 Adreno D3D12；默认直接读取 1280×800 BGRA8 桌面帧。若使用 JPEG 旧面板，请运行 arm64\WSMWindow.exe --matebook --jpeg。Open-Developer.cmd 是 x64 开发机的 127.0.0.1:18081 转发客户端。客户端不含操作系统、客体盘、驱动、账号信息或远程连接配置。Check-MateBook.cmd 只做隐藏窗口的合成图像回读自测，不能替代实际应用帧率测试；不能在 Session 0 下判断可见交换链是否正常。

**刷新率与帧率不是同一指标**。需要 120 Hz 内屏时，请在 MateBook 的 Windows 显示设置中手动选择内屏支持的刷新率，测完按需切回。为减少干扰，正式包不自动切刷新率，不注入测试输入，不注册任务，不抓屏。不要同时运行多个观看客户端做性能测量。原始模式是完整内存帧加 GPU 上传，不是跨 WSL 零拷贝。

G10 修正了高频滚轮队列：同方向相邻事件累积位移，保留反向、切换轴、按键和鼠标按钮边界。实机用同源测量版显示了真实桌面，并通过 DXGI 帧统计、屏幕区域核对与同一输入路径复核。打包的常规版不含测量逻辑，现阶段仅支持常用美式按键和组合键，未实现完整 IME、手势及剪贴板同步。

源码构建：在 source 目录运行 PowerShell .\build.ps1 -Arch both，需 Windows SDK、Visual Studio 2022 MSVC、Clang/LLD 和两种架构的静态运行库。可由 -Vc、-Sdk、-SdkVersion、-LLVM、-Arm64Lib 指定安装位置。SHA256SUMS.txt 仅用于完整性校验，不是厂商签名。GPL-3.0-or-later。
