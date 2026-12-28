# WSM · 自动进入 Finder

## 启动

在开发机双击 **D:\WSM\WSM-Finder.cmd**。保留命令行窗口，出现本地地址后打开 [开发机面板](http://127.0.0.1:18081/)。MateBook 本机也可以打开 [本机面板](http://127.0.0.1:8081/)。两者是同一个测试来宾，不要同时操作。默认会自动进入测试账户，浏览器在等候阶段只显示启动提示。出现 Finder 后点击画面即可操作。

- 默认仅运行 **30 分钟**；需要提早结束，使用下方 finish 命令，或在启动终端按 Ctrl+C 并等终端确认停止。关闭网页不会立即停止来宾。不要并发启动。
- Windows 键盘的 Ctrl 映射到来宾 Command，Shift / Alt 保持对应修饰键。支持普通英文字母、数字、部分英文标点、方向键、删除与常用快捷键。按键采用物理键位；输入法、所有系统保留快捷键和完整多媒体键未验收。点击全屏后，按 Esc 可退出全屏。可使用网页上的“新建窗口”“前往文件夹”“Esc”按钮。
- 鼠标单击、右击、相对屏幕位置和快捷键通过来宾内建 HID 通道。硬件光标独立于原始截图；网页使用本地指针。浏览器或宿主可能先截获某些快捷键。
- 面板只通过回环地址和既有严格校验的 SSH 连接提供，不要把它发布到局域网。项目的预置测试账户不是私人工作账户，采集脚本会留存画面证据。请勿输入真实账号、口令或私人资料。
- 入口依赖这台开发机的 WSL Ubuntu-24.04、已配置 SSH、在线的 MateBook 和项目既有镜像及隔离卷。不是可单独分发的 macOS 安装包。

### 命令

在开发机 D:\WSM 下用 PowerShell 运行。RUN_ID 是启动窗口输出的本轮目录名，不要用其他轮次。

~~~powershell
.\WSM-Finder.cmd
.\WSM-Finder.cmd --check
.\WSM-Finder.cmd --manual
.\WSM-Finder.cmd --finish RUN_ID
.\WSM-Finder.cmd --attach RUN_ID
~~~

以上是互斥用法，不要依次重复开机。check 仅本地校验；manual 禁止本轮自动输入；attach 只为仍在运行的同一轮重连开发机查看器，退出 attach 不停止来宾。默认启动终端正在提供转发时无需 attach。若开发机 18081 端口已由其他服务占用，不要停用其他服务；可在不使用转发的情况下启动下述单次 run，改从 MateBook 本机查看。

~~~powershell
wsl.exe -d Ubuntu-24.04 -- python3 /mnt/d/WSM/gpu-ops/g3/v22/launch_wsl.py run
wsl.exe -d Ubuntu-24.04 -- python3 /mnt/d/WSM/gpu-ops/g3/v22/desktopctl.py RUN_ID status
wsl.exe -d Ubuntu-24.04 -- python3 /mnt/d/WSM/gpu-ops/g3/v22/launch_wsl.py fetch --id RUN_ID
~~~

fetch 仅回传已有记录，不重启；如果状态仍为 boot / stopped=false，先核对这一个容器，勿强制再开一轮。SSH 中断时远端有独立的时限，不应假定已经停止。

## 自动登录的范围

启动器只把本地 iDroid README 记录的测试账户参数交给这一轮隔离来宾，不修改 Windows 登录设置、系统认证策略或原始卷。可见的启动提示代替网页登录界面；底层仍执行来宾正常认证。只匹配当前 1280×800 配置下的预置测试账户。

1. 在浏览器输入尚未开放时，核对窗口、进程、空输入框、账户名、头像和帮助图标。至少 3 个递增画面，首尾相隔至少 1 秒。
2. 只提交一次。没有识别到对应状态、登录未完成或发送故障不会触发反复尝试。等待超时转为手动。已进入桌面后不自动解锁。
3. 只有 Finder、Dock 和 WindowServer 同时存在，并实际匹配 Finder 菜单或 Dock 图标，才记录 desktop。仅有进程或仅有启动标志都不算。
4. 浏览器首屏主动取完整 JPEG；后续通过 X-WSM-After 询问新帧。无变化回复 204，保留上一帧，不生成假帧。切换应用、关闭菜单或静止后重新连接时，不需要多操作一次才能显示。
5. 使用原来的 Lavapipe、1024 MiB 共享模式与 1280×800 面板。仅当指定的前次容器已停、镜像和身份均匹配时，复制其三类 GPU 编译缓存；否则冷启动。冷启动时编译着色器可能持续数分钟。

## 记录与回退

本地记录在 D:\WSM\wsm-logs\RUN_ID 下。status.json 核对 stopped、after_verified、exit；panel/gate.json 记录自动提交和识别桌面的时间、次数以及首个桌面帧的哈希；panel/desktop.jpg 是该帧。panel/events.jsonl 和 process.jsonl 是测量源。controls.jsonl 只记录鼠标按下、释放和滚轮的类别、时间、帧号，不记录文本或键码。截图本身可能有可见测试信息。

- 恢复手动登录：使用 --manual，不必修改文件。旧版仍在 ../v21。
- txn-auto/launch.diff 和 txn-auto/ROLLBACK.sh 针对 launch_wsl.py 的副本；txn-view/ 下是查看器单文件的补丁和回滚。回滚脚本不会清除来宾卷内正常生成的文件，不应用于正在运行的容器。
- 基线和回滚命令均在一次性目录中执行。txn-auto/verify.py 仅模拟启动参数传送，不会登录；实机依据是 gate 和桌面图。verify_display.py 对本地会话采样复核，时间口径为采集开始后的单调时钟，静止画面不计为游戏帧率。

~~~bash
python3 verify_display.py /mnt/d/WSM/wsm-logs/RUN_ID
python3 txn-auto/verify.py
python3 txn-view/verify.py
~~~
