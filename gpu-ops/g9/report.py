#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
from verify_native import HERE, G8, V26, ROOT, LOG, RAW, RUN, AUTO, FAILED, CAP, mark, load, audit, out, digest
from pathlib import Path
import json,re

def link(title,p):
    mark(p)
    return f'[{title}](D:/WSM/{p.relative_to(ROOT).as_posix()})'

def table(data):
    names={'frame':'Finder 拖动','web':'Safari 滚动','light':'Safari 24 光源','calc':'计算器拖动','touch':'Finder 点击'}
    lines=['|任务 / 数据|修改前 → 修改后|变化|P95 帧间隔或延迟，毫秒|','|---|---:|---:|---:|']
    for k,label in names.items():
        r=data[k]['fps']
        a,b=r['control'],r['hardware']
        if k=='touch':s=f"{a['p50_ms']:.1f} → {b['p50_ms']:.1f} ms";change=r['latency_change_pct']
        else:s=f"{a[r['metric']]:.2f} → {b[r['metric']]:.2f} FPS";change=r['fps_gain_pct']
        lines.append(f"|{link(label,CAP/('sixty-'+k+'-verified.json'))}|{s}|{change:+.2f}%|{a['p95_ms']:.1f} → {b['p95_ms']:.1f}|")
    return '\n'.join(lines)

def roles(folder,y,diff):
    return ' · '.join(link(n,p) for n,p in [('修改文件',y),('补丁',folder/diff),('核验',folder/'VERIFICATION.txt'),('回滚脚本',folder/'ROLLBACK.sh')])

def build(data):
    cpu=data['cpu'];w=cpu['sixty']['workloads'];s=data['raw']['scroll'];d=data['raw']['drag']
    high=cpu['high']['hardware'];k=high['report'];totals=w['frame']['totals']
    a=totals['a']['per_frame'];b=totals['b']['per_frame']
    old=V26.parent/'v25'
    return f"""# WSM 原生桌面与 GPU 验收

**推荐入口**：在开发机运行 {link('WSM-MetalD3D-Window.cmd',ROOT/'WSM-MetalD3D-Window.cmd')}。双击是可移动的无边框窗口。也可以在 D:/WSM 用以下命令进入无边框全屏：

~~~powershell
.\\WSM-MetalD3D-Window.cmd --fullscreen
~~~

F11 / Alt+Enter 切换全屏，Alt+左键拖动，Alt+F4 退出，Ctrl 对应客体 Command。没有创建系统显示设备或替换 Windows 桌面。启动器自己创建的测试会话会随窗口退出而回收，最长 30 分钟。加 --attach 只连接已经运行的 WSM。出现错误时可用 {link('原 Fast 启动器',ROOT/'WSM-MetalD3D-Fast.cmd')} 和浏览器备用界面。{link('完整操作和限制',HERE/'README.md')} · {link('双架构客户端',LOG/'WSM-D3D12-Window.zip')} · {link('源码与 Git 分支',LOG/'MetalD3D-Native.bundle')} · {link('逐文件验收索引',out)}。

## 无边框 D3D12 到底做了什么

应用和 WindowServer 仍在客体运行。MetalD3D 在 **绘制阶段** 接管已验证的部分命令，GPU 写回客体渲染目标。独立的 Windows 客户端只负责 **显示阶段**：两张 BGRA8 后缓冲、DXGI flip-discard、最大帧延迟 1、按新帧 Present，不插帧。它不是把整个 macOS 变成一个原生 Windows 程序。未覆盖的应用绘制仍要走软件。

- x64 开发机默认通过回环转发接收 JPEG 局部更新，WIC 解码后在本机 GPU 呈现。{link('增量传输实测',HERE/'receipts/x64-patch-60.json')} 60 次 Present，60 次读回与解码输入逐字节相同。加 --raw 可接收原始 BGRA，远程传输带宽要求明显更高。{link('原始帧实测',HERE/'receipts/x64-direct-20.json')} 20 次 Present、20 次完整回读一致。开发机显卡是 NVIDIA，不把这部分的 Present 算成 Adreno 提交。
- MateBook 本地模式：在开发机运行 **WSM-MetalD3D-Window.cmd --server-only**，把压缩包复制到 MateBook 并解压，在交互式 Windows 会话双击 **Open-MateBook-Fullscreen.cmd**。只检查交换链可用 Check-MateBook.cmd。独立客户端退出后仍需在服务终端按 Ctrl+C。
- 客户端直接读取编码前的 1280×800 BGRA 帧。服务端在原始订阅有效时持有一份完整内存副本，按需为兼容网页和监测工具生成 JPEG；不是跨 WSL 的零拷贝共享纹理。每个原始帧 4,096,000 字节，60 FPS 对应约 246 MB/s，120 FPS 约 492 MB/s，均未计协议开销。非本机链路优先用默认压缩模式。
- MateBook Windows ARM64 的 {link('60 帧实测',HERE/'receipts/arm-live-60.json')} 和 {link('100 帧实测',HERE/'receipts/arm-browser-100.json')} 均为真实 WSM 图像、真实 Adreno 纹理、逐字节校验成功。100 帧指测试数量，**不是 100 FPS**。远程进程为 Session 0，{link('创建窗口交换链',HERE/'receipts/arm-synthetic.json')} 返回 0x887A0022。因此 ARM64 只确认离屏路径，实体屏交互呈现仍要用户在机器上验证。微软说明：[DXGI 错误码](https://learn.microsoft.com/en-us/windows/win32/direct3ddxgi/dxgi-error)、[Session 0 限制](https://learn.microsoft.com/en-us/windows/win32/api/dxgi/nf-dxgi-idxgifactory-createswapchain)。
- {link('自动联机自测',HERE/'receipts/automatic-test.txt')}：--probe --raw 完整启动、识别客体桌面、隐藏窗口 Present、读回、回收返回 0。{link('本轮端到端记录',RUN/'status.json')} 中原始租约期间收到并确认 {data['native']['native']} 张缓冲。无边框交互键鼠未在用户可见的实体窗口里操作；现有浏览器键鼠及 {link('显示回退',RUN/'browser/delta-check.json')} 独立通过。{link('真实客体 Safari 画面',RUN/'browser/arm-light-view.jpg')} 为面板截帧，不是物理屏照片。
- {link('解压和重建',HERE/'receipts/zip-check.txt')}：两种架构重新从压缩包源码构建，SHA-256 均与包内可执行文件相同。包校验和 {data['zip']}。不含客体系统、私有着色器或远程配置。

## 虚拟显示器的收益有多大

未安装 IDD，也没有把无显示输出的测试当成真实显示器。在同一桌面，分两种状态做 ABBA BAAB。A 为正常传图，B 仅把编码前的共享帧完整取到内存并确认缓冲，不做显示转换、JPEG 编码和浏览器绘制。两侧都在相同的输入帧上检测有效变化。每侧四组、每组取中间 5.5 秒。B 是无显示的上限参考，不是原生窗口的可见帧率。

|场景|正常传图 → 仅内存接收，变化帧/秒|相对变化|共享帧到浏览器画布中位数|
|---|---:|---:|---:|
|{link('Finder 拖动',RAW/'screen-comparison-drag.json')}|{d['totals']['web']['changed_fps']:.2f} → {d['totals']['raw']['changed_fps']:.2f}|{d['raw_gain_pct']:+.2f}%|{d['times']['to_canvas']['p50_ms']:.2f} ms|
|{link('Safari 滚动',RAW/'screen-comparison-scroll.json')}|{s['totals']['web']['changed_fps']:.2f} → {s['totals']['raw']['changed_fps']:.2f}|{s['raw_gain_pct']:+.2f}%|{s['times']['to_canvas']['p50_ms']:.2f} ms|

链路延迟用回环请求最短往返校时，包含传输、解码与画布更新，不含液晶扫描，也不是点击到光子的延迟。各环节并行，不可将这 14–16 ms 全部从一帧时间相减。对本项目而言，直接窗口的优势主要是交互集成和降低延迟的机会。单独添加 Windows 虚拟显示器不会把软件光栅化转成硬件着色。参见 [Windows 间接显示驱动](https://learn.microsoft.com/en-us/windows-hardware/drivers/display/indirect-display-driver-model-overview)、[DXGI flip 模型](https://learn.microsoft.com/en-us/windows/win32/direct3ddxgi/for-best-performance--use-dxgi-flip-model)。

## 60 / 120 Hz：改变上限与减少 CPU 负担

旧入口默认 24 Hz，面板另有 60 Hz 硬上限。v26 把面板上限提高至 120 Hz，Fast 与 Window 默认 60 Hz。加 --hz 120 可测试 120 Hz 节拍。**不代表实得 60/120 FPS。** 60 Hz 需要每帧约 16.67 ms，120 Hz 约 8.33 ms。早先的滚动 CPU 采样中，硬件绘制约 0.87 ms/面板帧、GPU 显示处理约 1.42 ms，约 101 次绘制仍由软件完成。核毫秒是多个线程累计 CPU 时间，不是可直接相加的帧间隔。

同一个 60 Hz 会话下，A 和 B **都启用 Adreno**。只切换小块软件绘制的线程策略和多信号等待策略。B 对最多两个有效图块且无查询的任务只唤醒一个光栅工作线程；其余正常并行。对等待多个完成信号的旧循环，先快速检查四轮，再在时间允许时让出 CPU 35 微秒。没有减少分辨率或增加重复帧。

{table(w)}

Finder 的光栅线程调度计数从约 {a['raster_switch']:.0f} 降至 {b['raster_switch']:.0f} 次/面板帧，gpu-host 总 CPU 时间从 {a['host_cpu']:.1f} 降至 {b['host_cpu']:.1f} 核毫秒。八图块阈值相对双图块的短测为 {w['width']['fps']['fps_gain_pct']:+.2f}%，未选用。该次桌面监测 {cpu['sixty']['seconds']:.1f} 秒，{cpu['sixty']['polls']} 轮无中断。帧率来自客户端有效测量区间，CPU 采样与点击分开。{link('调度对照索引',LOG/'MetalD3D-G8-evidence.json')}。

{link('120 Hz 独立交叉对照',LOG/cpu['high']['run']/'actual-metal-result.json')} 两侧均让 GPU 传图，只开关显卡实际绘制：Finder {k['control']['fps']:.2f} → {k['hardware']['fps']:.2f} FPS，{k['fps_gain_pct']:+.2f}%，P95 {k['control']['p95_ms']:.1f} → {k['hardware']['p95_ms']:.1f} ms。两组启用时实际再完成 {sum(z['retired'] for z in high['counts']):,} 条硬件绘制。不能把两次不同试验的百分比相加。

### 边界与被拒绝的实验

受限于软件回退和同步，尚未覆盖全部 Metal。单独的影子测试中有一类操作最大通道差 37/255，未纳入发布策略。另一次扩大准入的实验在 Safari 中出现 0x887A0020，已隔离回收，未写入默认配置；{link('拒绝记录',FAILED/'EXPERIMENT_REJECTED.json')}。新版实验收尾检查会拒绝该错误，即使桌面之前已经启动。随后稳定配置重新跑通。{link('此前 Metal 接入与应用对照报告',LOG/'MetalD3D-WSM.md')}。

## 可复查的文件级改动

- Window 调度：--check 由 Fast 的纯包检查 → 加做 D3D12 隐藏窗口四帧 Present 和回读 → 回滚到纯包检查，三次退出 0。{roles(HERE/'txn-window',ROOT/'WSM-MetalD3D-Window.cmd','window.diff')}。
- v26 --hz 120 --check：不接受 120（2）→ 接受且预检通过（0）→ 重新拒绝（2）。{roles(G8/'txn-fps',V26/'start_desktop.py','start_desktop.diff')}。
- 原 v25 的 WSM_RENDERER：不传 → adaptive → 不传，三次模拟均为 0。{roles(old/'txn-render',old/'runner.py','runner.diff')}。
- 应用恢复：漏判计算器前台桌面 → 正确识别 → 恢复漏判，登录图与缺进程一直被挡住。{roles(old/'txn-desktop',old/'autologin.py','autologin.diff')}。
- v24 的 ring 参数：0 → 1 → 0，三次模拟均为 0。{roles(old.parent/'v24/txn-gpu',old.parent/'v24/runner.py','runner.diff')}。

各 ROLLBACK.sh 脚本只用于指定的独立文件副本，不是整套系统卸载程序。旧入口一直保留，若只想换回原显示方式直接使用相应启动器。
"""
if __name__=='__main__':
    data=audit()
    assert json.loads(out.read_bytes())==data
    text=build(data)
    report=LOG/'WSM-Native.md'
    report.write_text(text)
    paths=re.findall(r'\]\(D:/WSM/(.*?)\)',report.read_text())
    for rel in paths:mark(ROOT/rel)
    print(report, len(paths),'local links validated',digest(report))
