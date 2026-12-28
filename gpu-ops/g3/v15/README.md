# WSM G3 v15 实机采集

本轮用开发机 WSL 已配置的 SSH 访问 MateBook E Go。不依赖任何 Codex CLI。保留原固件、原始卷、现有标签、权限和信任策略。正式登录窗仍须看实机回传画面。

## 实机入口

在开发机 Windows PowerShell 执行。完整启动时请保持终端开启，观测期间不要输入登录信息。

```powershell
wsl.exe -d Ubuntu-24.04 -- python3 /mnt/d/WSM/gpu-ops/g3/v15/launch.py run
```

| 子命令 | 行为 |
|---|---|
| `check` | 仅本地打包、补丁应用和 Python 语法检查。需要 Python 3.10+ 和 Git。 |
| `audit` | 核对 SSH 主机及实机环境，读取 v14 既有日志中的文件操作计数。在 MateBook 新建本次工作目录，只读检查镜像和卷，不启动来宾。 |
| `run` | 完成 audit、ARM64 原生编译和一次约 160 秒的实测。通过 Docker 只读绑定替换本轮容器内的 ikernel 和面板脚本。测试结束后停止本轮容器，复查隔离和基线，回传摘要。 |
| `fetch --id <本轮目录名>` | SSH 中断时按终端打印的编号重新取回证据。写入另一个本地目录，不再开机，不覆盖上次文件。若现场显示 boot 或 stopped=false，先核对该容器运行状态。 |

脚本仅走现有的 SSH 身份和已知主机记录，启用严格主机校验。执行目标固定为项目记录的 MateBook、Ubuntu-24.04、huawei 账户。远端 Python 采用原环境 3.12，编译依赖 CMake、Ninja、G++、Docker。源文件从共享目录的 ref/idroid-head 取出，在临时目录依次应用 v11、login、fs15、v15-ipc 补丁后传送。本轮使用既有 v11 诊断镜像和独占的 v10 测试副本卷。启动会更新该副本中的运行态文件，前后各在实机保存一份 g2out。启动前后均检查卷标记和既有镜像，运行参数为 Lavapipe、1280×800@128、15 Hz。

## 读取结果

本地目录位于 `D:\WSM\wsm-logs\wsm-g3-v15-日期-时间-随机号`。远端目录位于 `~/wsm/logs/` 下，名称相同。

- 先看 status.json 的 phase、exit、stopped、after_verified。run 退出 0 表示取得候选对，需要人工复核。2 表示没有候选对，检查 first_jpeg 区分单帧和无图。1 表示执行错误。audit 的 0 只表示预检成功。
- summary.json 汇总 32006 同步调用的实际返回、显示选择器、交换记录和候选图。observations.log 仅保留明确允许的元数据，时间为宿主读取输出时的 UTC 时间。检查采集上限、解析警告和缺采样，再对缺失事件下判断。不开启 trap、enter 或 path，不保存通用 Docker 日志。
- previous.json 只复用指纹相符的 v14 旧日志，files.json 按本轮进程、线程、描述符、命令和错误归类。ready.json 将 XPC 接收权、登记、就绪、工作循环和出队关联。相同线程的重试时间与就绪通知重叠只构成进一步调查的线索。
- panel/summary.json 和 panel/events.jsonl 提供帧号、哈希和差异范围。first.jpg 是首张有可见内容的候选，a.jpg 与 b.jpg 是待复核的变化对。Web 脚本原本就将 1280×800 缩到 720×450，新增响应头随 JPEG 同锁记录序号，不改像素。
- 登录窗出现后可在 MateBook 的 http://127.0.0.1:8081 上点一次无敏感内容的焦点控件，无需输入账号或密码。面板只附加成功转发的按下次数和转发前帧号，不采集坐标或按键。若两张画面之间恰有一次按下、帧号相符且从旧帧最后观测到新帧不超过 5 秒，优先保留该对并标记 pair.brackets_press。仍须核对画面确为 macOS 登录窗且焦点或控件实际变化，排除背景动画。本工具不注入输入。

## 本地复现

在本目录运行。Python 测试需要 Pillow。fs 测试设置 CXX 后会编译日志辅助函数。ipc/check_patch.py 可传入 --compiler 指定 Clang++ 来运行挂钩测试。crosscheck.py 使用 Zig 0.14.1 交叉编译临时 ARM64 动态 ELF，仅用于验证，实机使用原生 CMake 静态构建。

```sh
python3 launch.py check
python3 frames/test_panel_capture.py
python3 ipc/test_ready_chain.py
python3 ipc/check_patch.py --compiler clang++
CXX=c++ python3 fs/test_fs15.py
python3 test_integration.py
python3 crosscheck.py zig
```
