#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
from verify import *
def lk(name,file):
    assert file.is_file() and file.stat().st_size>0
    return f'[{name}](D:/WSM/{file.relative_to(ROOT).as_posix()})'

def md(v):
    a,b=v['workloads']['finder'],v['workloads']['safari']
    ca,cb=v['cost']['finder'],v['cost']['safari']
    def summary(name,z):
        return f"|{name}|{z['confirmed_frames']} / {z['duration']:.2f} s|{z['confirmed_fps']:.2f}|{z['content_fps']:.2f}|{z['best_round']:.2f}|{z['p95_ms']:.1f} ms|{z['put_p50_ms']:.2f} ms|"
    t='\n'.join(summary(n,z) for n,z in [('Finder 拖动',a),('Safari 滚动',b)])
    rows2='\n'.join(f"|{i+1}|{x['elapsed_start_s']:.1f} s|{x['confirmed']*1000/x['ms']:.2f}|{y['elapsed_start_s']:.1f} s|{y['confirmed']*1000/y['ms']:.2f}|" for i,(x,y) in enumerate(zip(a['trials'],b['trials'])))
    return f"""# MateBook 内屏实测 · WSM D3D12 无边框桌面

**已在 MateBook 上实际显示和交互，未达到 120 FPS。** 不是开发机的 NVIDIA 窗口，也不是之前的 Session 0 离屏回读。本次是 Windows ARM64 交互会话 1，DXGI 选择 Qualcomm(R) Adreno(TM) 8cx Gen 3 的硬件队列。在 1600×2560 内屏上显示 1280×800、1:1、无标题栏的桌面窗口。未使用 3840×2160 虚拟输出，未把窗口内的画面等同于全屏原生分辨率。

{lk('MateBook 客户端',LOG/'WSM-MateBook-G10.zip')} · {lk('启动 WSM',ROOT/'WSM-MateBook-120.cmd')} · {lk('安装和键位',HERE/'README.md')} · {lk('实机日志',D/'result.txt')} · {lk('证据与哈希索引',PATH)} · {lk('Git bundle',LOG/'MetalD3D-MateBook.bundle')}

## 测量口径

两端均设置 120 Hz，Windows 实际输出路径报告 120000/1000；测试前、后均为 60000/1000。只临时改变内屏显示模式。目标每帧预算约 8.33 ms。无边框的双缓冲 flip-discard 交换链最大排队延迟为 1，按新桌面帧执行 D3D12 上传、拷贝及 Present(1,0)。使用本机回环的 BGRA8 原始图像，不通过远程浏览器解码；应用绘制仍由 WSM 的 MetalD3D 和软件后备共同完成。

每项 8 轮，每轮 6 秒，分四个时段交叉进行。Finder 为活动窗口水平拖动，Safari 为客体浏览器中本机 90 卡片长页连续滚动，非网络速度测试。均取实际时长加权。只统计客户端拿到的新 WSM 帧序号，匹配 DXGI GetFrameStatistics 观测到的呈现编号；不按调用次数、输入频率、JS 回调或屏幕刷新数计帧。初次统计切换时出现 {v['stats_errors']} 次统计未同步，未补造数据。[微软关于呈现计数的说明](https://learn.microsoft.com/en-us/windows/win32/api/dxgi/ns-dxgi-dxgi_frame_statistics)

|场景|新帧 / 时间|确认 FPS|严格内容变化 FPS|最佳单轮 FPS|新帧间隔 P95|窗口提交中位耗时|
|---|---:|---:|---:|---:|---:|---:|
{t}

这是操作时看到的桌面更新率，不是应用内部的渲染计数。全程收到 {v['unique']} 个连续的桌面帧序号，DXGI 统计中观测到 {v['observed']} 个对应的呈现编号。未观测到的是退出前最后一帧，不在运动区间内。测试区间的 {a['frames']+b['frames']} 个新帧均有对应编号。呈现统计允许在一轮提交结束后才被读到，统计读取时间不是提交时间。

内容变化按 Finder 标题位置变化超过 1 像素或 Safari 卡片色带明显变化计。窗口提交耗时只包含本机上传、命令和 Present 返回，不是端到端延迟。P95 按同轮相邻新帧间隔计算，不包含静止和复位。DXGI 计数和实屏抽样验证不等于摄像机或光电仪器对每次扫描的测量。

|轮次|Finder 起始|Finder FPS|Safari 起始|Safari FPS|
|---:|---:|---:|---:|---:|
{rows2}

{lk('各轮区间和输入',D/'trials.csv')} · {lk('客户端新帧',D/'frames.csv')} · {lk('DXGI 记录',D/'statistics.csv')} · {lk('Safari 页内独立记录',LAB/'panel/webkit.jsonl')}

## 输入、持续性和实屏核验

- 同一可见窗口持续 {v['duration_ms']/1000:.2f} 秒，{v['checks']} 次心跳中前台、连接、内屏目标、窗口可见均正常，最大采样间隔 {v['max_gap_ms']:.1f} ms，无遮挡返回或输入失败；静止时无需重复刷新。结束前再次通过右键和 Esc 验证。{lk('心跳明细',D/'heartbeat.csv')} · {lk('WSM 独立监测',LAB/'continuity.json')}
- {v['visible_checks']} 次在窗口覆盖的实际屏幕区域对照完整 RGB，{v['screen_exact']} 次逐像素一致，最大平均绝对通道误差 {v['worst_mae']:.4f}/255。保存的是通过实屏比对的 WSM 源帧，不保存窗口外内容。{lk('比对记录',D/'witness.csv')}
- 测试由该窗口的 Win32 消息进入生产版的输入处理与真实 WSM HID，不是人工按键，也没有向其他应用发送键盘数据。右键菜单、Esc 关闭、Ctrl+Shift+G 映射至 ⌘⇧G、输入 wsm27、标题栏移动、切换应用、Safari 滚轮和空闲恢复均有画面证据。{lk('右键菜单',D/'menu.png')} · {lk('键入文字',D/'keyboard.png')} · {lk('结束时右键',D/'idle-menu.png')} · {lk('结束时返回',D/'idle-return.png')}
- 初次高频滚动触发原队列 164 次失败，该次测试中止且不混入统计。修正后，相邻同向滚轮合并位移而不跨越反向、换轴和按键边界。正式运行包括 {v['wheel_messages']} 次滚轮输入，{v['merged']} 次合并，发出与确认的总位移均为 {v['wheel_units']} 单位，输入请求确认 {v['input_acked']} 次。鼠标移动保留最新点，不要求每个中间点都单独上屏。
- {lk('Finder 画面',D/'finder-0.png')} · {lk('Safari 起始画面',D/'safari-top.png')} · {lk('Safari 滚动后',D/'safari-3.png')} · {lk('早期失败记录',PRE/'result.txt')}

## 对照与未通过的轮次

第一轮 10 分钟中，{v['prior']['samples']} 次心跳均显示窗口可见、连接正常且位于内屏，但在第 {v['prior']['missing_focus'][0]/1000:.3f} 秒有一次非前台，严格验收返回 1。该时间在应用测速区间之外，与另一项客户端检查时间相近，不能确定因果。该轮 Finder {v['prior']['fps']['finder']['confirmed_fps']:.2f}、Safari {v['prior']['fps']['safari']['confirmed_fps']:.2f} FPS，仅作参考，未并入主结果。{lk('首轮心跳',HERE/'receipts/mb-direct-02/heartbeat.csv')} · {lk('首轮结果',HERE/'receipts/mb-direct-02/result.txt')}。正式复测未更换二进制或放宽判据，没有并发运行其他 Windows 客户端。

## 为什么没有 120 FPS

在第二个时段按完全落入试验帧序号范围的整秒样本计算，上游实际只交付约 {ca['source_fps']:.1f} / {cb['source_fps']:.1f} 个新帧每秒（Finder / Safari）。每个面板帧平均 {ca['software']:.1f} / {cb['software']:.1f} 条绘制仍为软件路径。光栅线程合计分别约 {ca['raster_cpu_core_ms']:.1f} / {cb['raster_cpu_core_ms']:.1f} 核毫秒，硬件绘制计时约 {ca['gpu_draw_ms']:.2f} / {cb['gpu_draw_ms']:.2f} ms。核毫秒不能当作串行耗时相加。该采样显示上游绘制、合成和同步是主要优化方向，不能把帧率缺口都归因于显示器。{lk('CPU 与 GPU 原始采样',LAB/'cost-confirm-cycle.json')}

输入也需要独立检查。Finder 的 {a['events']} 条移动消息、Safari 的 {b['events']} 条滚轮消息，在各自的测速及收尾区间分别对应 {a['ack_inc_settle']} 和 {b['ack_inc_settle']} 次 HID 请求确认（含松键等收尾操作）。请求会合并，因此不能等同于丢包或按键采样频率。下一步可对比不依赖鼠标的连续动画和相同负载下的滚动，分别记录 HID 到达、WindowServer 合成和桌面发布的时间，区分输入等待和渲染等待。

全会话 {v['metal']['taken']:,} 条硬件绘制、{v['metal']['software']:,} 条软件绘制、{v['metal']['memo']:,} 条缓存复用。以上为次数，不是耗时或像素占比。窗口是呈现客户端，不会把全部未支持的 Metal 指令改成 GPU 工作。{lk('会话终态',LAB/'status.json')}

## 复现与回退

在开发机运行 WSM-MateBook-120.cmd --demo。已在 MateBook 当前账户的 %LOCALAPPDATA%\\WSM\\WindowChecks\\G10-94aab09d 放置并校验便携版，双击 Open-MateBook.cmd；如需全屏按 F11。测试程序独立于普通客户端；后者不会自动切换 Windows 刷新率。ARM64 压缩包内的正式可执行文件已在同一交互会话通过 --matebook --check。{lk('正式文件自测',HERE/'receipts/client-check.json')} · {lk('重建校验',HERE/'receipts/zip-check.txt')} · {lk('队列改动',HERE/'txn/input.patch')}

同样的 --check：原入口 60 Hz 并检查开发机窗口 → 新入口 120 Hz 仅做服务端预检 → 回滚副本恢复原流程，退出码均为 0。回滚仅用于显式给出的文件副本。{lk('修改文件',ROOT/'WSM-MateBook-120.cmd')} · {lk('补丁',HERE/'txn/matebook.diff')} · {lk('核验',HERE/'txn/VERIFICATION.txt')} · {lk('回滚',HERE/'txn/ROLLBACK.sh')}。

G9 原核验：仅检查包 → 增加 4 次呈现与回读 → 回滚后仅检查包，退出码均为 0。{lk('上次入口',ROOT/'WSM-MetalD3D-Window.cmd')} · {lk('上次补丁',HERE.parent/'g9/txn-window/window.diff')} · {lk('上次核验',HERE.parent/'g9/txn-window/VERIFICATION.txt')} · {lk('上次回滚',HERE.parent/'g9/txn-window/ROLLBACK.sh')} · {lk('原生接入报告',LOG/'WSM-Native.md')}

已结束 WSM 测试会话，完成退出后校验；测试客户端和临时任务均已清理，正式便携版保留。{lk('清理记录',HERE/'receipts/cleanup.txt')} · {lk('测试日志',HERE/'txn/WORKLOG.md')}
"""
if __name__=='__main__':
    result=verify()
    assert read(PATH)==result
    report=LOG/'MateBook-Display.md'
    report.write_text(md(result))
    links=re.findall(r'\]\(D:/WSM/(.*?)\)',report.read_text())
    assert all((ROOT/p).is_file() for p in links)
    print('reopened',report,len(links),'links',sha(report))
