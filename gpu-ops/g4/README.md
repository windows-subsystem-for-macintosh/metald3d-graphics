# WSM · Adreno 输出试验（v24）

- 使用 [WSM-Adreno.cmd](../../WSM-Adreno.cmd)，无需重编译。默认会在已配对的专用测试环境中启动隔离会话，用实验账号进入 Finder；手动登录加 `--manual`。保持终端打开，浏览器访问 http://127.0.0.1:18081/ 。Ctrl+C 请求正常结束；单次最多 30 分钟。
- 检查包用 `WSM-Adreno.cmd --check`。对照用 `--scanout cpu`（相同色彩转换/脏块算法）或 `--scanout legacy`（IDFB 整帧）。`--hz 24 --workers 6` 是上限/线程数，不保证 24 FPS。旧 [WSM-Finder.cmd](../../WSM-Finder.cmd) 独立可用。
- 交付版本在 [ring](ring) 和 [v24](../g3/v24)，以 v24 的 [launch_wsl.py](../g3/v24/launch_wsl.py) 组包为准。g4 根目录的 engine、着色器、构建脚本和 ring 外的扫描输出文件用于前一代比较。prepare-g4.py、upgrade-panel.py、make-engine.py、mkdiff.py、ring/connect.py、ring/ring.py 是一次性开发记录，不是更新或启动命令，**不要在当前版本上重跑**。
- 重新构建：Windows SDK 在 ring 下执行 `dxc.exe -T cs_6_0 -E main -O3 -Fo panel.dxil panel.hlsl`。ARM64 WSL 构建机需要 G++、JPEG 开发包、/dev/dxg、/usr/lib/wsl/lib 和解包在 g4/debs/headers/usr 的 DirectX-Headers 软件包（许可见 LICENSE-DirectX-Headers.txt）；在 g4/ring 下运行 `bash build-native.sh`。保留原 GPU 无法使用时的失败结果，不以软件适配器冒充 Adreno。
- 桌面链是 Lavapipe 绘制 → IOSurface → 三槽共享缓冲 → D3D12 颜色转换 / 脏块 → CPU JPEG → 浏览器。浏览器丢帧时请求整帧。GPU 资源 fence 是输出阶段的同步，不代表取得了客体所有 Metal 命令。
- [MetalD3D](../../MetalD3D/README.md) 是单独的 Git 仓库，走 AIR → HLSL → DXIL → D3D12。已有独立回放；本启动器不依赖它，尚未替换 WindowServer 绘制。
- 结果、运行编号和回滚范围见 [实测记录](../../wsm-logs/WSM-G4-Adreno.md)。
