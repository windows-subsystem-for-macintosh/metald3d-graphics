# WSM Window · D3D12 无边框桌面

本程序是 WSM 的显示客户端，不是独立的 macOS 系统。Windows 端创建无标题栏窗口和双缓冲 DXGI flip-discard 交换链，不创建虚拟显示驱动，不切换显示模式，也不替换 Windows Shell。客体的应用和 WindowServer 仍由 WSM 运行，原有 MetalD3D 决定哪些绘制真正交给 GPU。

## 已配置的开发机

在 D:\WSM 启动：

~~~powershell
.\WSM-MetalD3D-Window.cmd --fullscreen
~~~

- 不传参数是可移动的无边框窗口。F11 或 Alt+Enter 切换无边框全屏，Alt+左键拖动窗口，Alt+F4 或 Ctrl+Alt+Q 关闭。画面保持 16:10，非同比例屏幕会出现黑边。进入全屏不使用独占模式。Ctrl 映射为客体的 Command。
- 默认走局域网友好的 JPEG 局部更新：Windows WIC 解码后，D3D12 提交。若需原始 BGRA 路径，在本启动器后加 --raw。远程链路一般不推荐整帧未压缩模式。--demo 可打开会话内的 Safari 测试页，--manual 需先在原浏览器查看器手动登录。
- 由本启动器创建的会话在退出窗口后自动请求回收，并等待基线核对。正在运行的 WSM 会话用 --attach 加入，关闭窗口不会关掉原会话。只读检查用 --check；--probe --raw 会完整启动、隐藏窗口验证一帧并退出。测试会话上限 30 分钟。不要关闭正在等待回收的命令行。
- 浏览器备用入口 http://127.0.0.1:18081/ 。没有桌面就绪信号不接收原始图像。原版 Fast 启动器默认不启用原始端点，可以用 --attach 加入其 JPEG 输出。
- 仅映射常用美式键盘键码、组合键、鼠标按键和滚轮；未实现 IME 文本注入、音频、剪贴板、手势或多显示器。原始画面是 1280×800 BGRA8 SDR。不是零拷贝：接收程序上传 BGRA 字节到本机交换链。

## MateBook 原生 ARM64 窗口（建议在该机本地运行）

1. **在开发机**运行 D:\WSM\WSM-MetalD3D-Window.cmd --server-only，保留控制台。首次编译可能较慢，等待桌面就绪。
2. 将本机生成的压缩包复制到 MateBook 后完整解压。**在 MateBook 的交互式 Windows 会话**中双击 Open-MateBook.cmd。它使用原生 ARM64、Adreno 和 127.0.0.1:8081 的 BGRA 通道。若使用普通 Fast 会话，改运行 arm64\WSMWindow.exe --matebook --jpeg。
3. 只验证交换链可以双击 Check-MateBook.cmd。请不要从 Windows 服务或 SSH 的 Session 0 运行交互窗口；本次远程会话创建交换链返回 0x887A0022。这个环境中用 --offscreen 验证了硬件纹理处理，不代表物理屏幕显示通过。
4. 关闭独立客户端不关闭由 --server-only 创建的会话；回到第一步控制台按 Ctrl+C 并等待回收。

Open-Developer.cmd 使用 x64 客户端连接本地 127.0.0.1:18081，需要已运行的 WSM 转发；它不会安装任何东西。所有 HTTP 请求仅允许预置回环端口，禁用代理、自动重定向、Cookie 和 HTTP 自动身份验证。不需要在客户端填写任何密码。使用可信的本地环境；不支持把此端点开放到公网。

## 验证范围

- x64 开发机：真实 D3D12 硬件，无边框隐藏窗口、两张后缓冲、最大帧延迟 1。调用 Present 并逐字节核对回读。测试包含原始 BGRA 和 JPEG 局部更新；JPEG 路径比的是解码后的输入与 GPU 回读，不是有损图片和原始像素相等。
- MateBook：ARM64 Adreno 上真实客体画面分别通过 60 帧和 100 帧离屏读回；帧数不是帧率。没有远程强行打开用户桌面的窗口。
- 窗口化并不会把低帧率画面变成 60/120 FPS，亦不等于全部 Metal 操作原生化。无边框窗口的主要用途是直接显示、全屏切换和输入路径。

## 源码构建

Windows 11、Visual Studio 2022 的 MSVC 14.44、LLVM clang-cl / lld-link 和 Windows SDK 10.0.26100。解压包的 source 目录或项目的 gpu-ops/g9 目录中，在 PowerShell 调用 .\build.ps1 -Arch x64 或 -Arch arm64。可用 -Vc、-Sdk、-SdkVersion、-LLVM、-Arm64Lib 指定自有工具路径和 ARM64 静态运行库。输出在 build\架构 之下。脚本不联网。随附 SHA256SUMS.txt 是一致性校验，不是厂商签名。许可证 GPL-3.0-or-later。
