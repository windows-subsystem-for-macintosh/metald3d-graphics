# WSM v25：在应用操作时验证 Adreno 绘制

在已配置开发机的 D:\WSM 用 PowerShell 运行。不要更换 Windows 或 WSL 的系统驱动。测试卷与原卷独立；浏览器页面、设备队列、编译工作进程只在本次会话运行。每次上限 30 分钟。

~~~powershell
.\WSM-MetalD3D.cmd --check
.\WSM-MetalD3D.cmd --demo
~~~

1. 保持终端开启，看见 desktop 后，从开发机浏览器打开 http://127.0.0.1:18081/ 。点击画面把键鼠交给客体，Ctrl 映射到 ⌘。登录通过原有测试用户正常输入完成；需要自己登录加 --manual。
2. 在 **WSM 里的 Safari** 而不是 Windows 浏览器打开 http://127.0.0.1:8789/ 。运行 12 秒，刷新重播。切换 http://127.0.0.1:8788/ 看带像素回读的三角形，http://127.0.0.1:8787/ 测试持续滚动。只在 --demo 时存在，不暴露到局域网。
3. 另开一个 PowerShell，在相同目录运行下行命令。它只读取本地状态，不启动或终止 WSM。把鼠标放在查看器顶栏也可查看累计计数。

~~~powershell
.\WSM-MetalD3D.cmd --stats 15
~~~

每行是约 1 秒区间的增量。draws = GPU + CPU + memo。GPU 表示 GPU 光栅化并回写的调用，dynamic 是其中动态学习后启用的子集；memo 为精确匹配已完成的图层，不能再算成 GPU 工作。tests 是对照次数，submits 和 GPU-ms 包括对照提交及拷贝。panel-frames 不是最终看见的 FPS。静止桌面出现全零行是正常的。计数属于整个会话（包括 WindowServer），不是应用进程独立占用率。

正常使用可不传 --demo。默认采用 balanced + adaptive。--renderer hardware 只用本机预先验证的组合，未匹配时仍走软件；--renderer verify 只对照、软件上屏；--renderer reference 不挂载 MetalD3D，直接使用原软件驱动。--preset core 选择先前的四条规则。--renderbox-gpu 仅供兼容性测试。legacy 只指 CPU 显示编码。结束时在第一个终端按 Ctrl+C，等待校验完成，勿强关控制台。

## 开发验证

先用 --demo --benchmark 显式启动独立的平衡版测试会话并确认画面，复制终端打印的会话目录名，不是路径。普通会话拒绝切换。保持 1280×800、1× 缩放。以下命令需使用装有 Playwright 及浏览器运行时的 Node 环境。在每个项目开始前手动确认当前客体窗口和内容，避免向其他窗口送入事件。

~~~powershell
cd D:\WSM\gpu-ops\g3\v25
$env:WSM_RUN = '替换为本次 wsm-g3-v25- 开头的会话目录名'
# 仅在活动 Finder 窗口约 656×298 且居中、顶部 y=30 时执行
node bench_release.cjs drag my-finder abba
# 先打开客体 8787，确认吸顶深色标题和卡片
node bench_release.cjs scroll my-web baab
# 先打开客体 8789，待动画结束
node bench_release.cjs scene my-light abba
wsl.exe -d Ubuntu-24.04 -- python3 -B measure.py $env:WSM_RUN my-light abba
~~~

A：同一适配器的原软件 draw 分支；B：完全相同会话使用交付的 GPU 队列。测试器在命令缓冲区边界切换，核对宿主和客体计数并在退出时恢复 B。相同的标签不会覆盖。启动后最初一段软件分支会记录调试形状。要测稳态，请在普通预热操作后用不重复的 quiet- 前缀，脚本会检查记录是否已停止增长。正式复测使用四组或八组，报告列出原始数据、条件和限制。测量脚本不是日常使用的必要条件。

测量计算器窗口需要将客体“计算器”设为活动窗口，红色关闭按钮初始中心约 (216, 300)。脚本识别红黄按钮并移动至中央测试区后才开始计时，若无法识别就退出。示例：node bench_release.cjs calculator my-calc baab 。记录的是窗口合成运动，不是应用内部的数学性能。

测试器正常结束时恢复硬件模式。如测试进程被强制中断，可在 v25 目录用 wsl.exe -d Ubuntu-24.04 -- python3 -B switch_release.py $env:WSM_RUN b 恢复本次标记的测量会话；也可 Ctrl+C 正常退出后重启。普通非测量会话不支持这个命令。

## 小窗口与纹理多级采样

当小窗口移动频繁、GPU 的提交次数很多时，可以停止当前会话，在 D:\WSM 试用下列独立预设。它不改默认规则，切回只需正常启动。

~~~powershell
.\WSM-MetalD3D.cmd --preset compact --renderer hardware
~~~

此模式是小窗口交叉测试对应的固定策略，只使用五条已校准规则。小型降采样 pass 的独立启动门槛为 2,048 像素；只在能证明所有取样都使用相同显式整数 LOD 时，才收窄到那一级纹理。程序更新和不确定的调用仍使用软件。只传 --preset compact 而不传 --renderer hardware 则保留新程序学习，并按最近四次对照的耗时优先把较慢的小纹理绘制合并进已有批次。学习模式和固定模式不是同一性能数据。

可另加 --scanout adreno 使用独立 D3D12 区域输出。它改变传图方式，与应用绘制的硬件加速分开计数，适合额外验证；不作为上述软件与 GPU 的性能对照条件。项目的主分支保持已验证的平衡版，compact 对应 Git 的 uniform-mip 分支，不要给旧渲染器直接套用新的绑定格式。
