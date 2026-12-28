#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""G7 addendum inserted between primary tests and the diagnostics."""
import json
from pathlib import Path


def section(root,ops,logs,link):
    src=logs/'MetalD3D-Compact-evidence.json'
    d=json.loads(src.read_bytes())
    cal=d['calibration']
    comp=cal['comparison']['results']
    paired=cal['switch']['results']
    pilot=cal['pilot']['results']
    a,b=comp['control'],comp['hardware']
    dual=d['dual']
    scan=dual['scanout']
    m=dual['counters']
    current=logs/dual['run']
    first=logs/cal['run']
    new=logs/cal['repeat']
    recovery=ops/'txn-desktop'
    cross=[]
    for kind,title,stem in [('finder','Finder 窗口拖动','compact-finder'),('safari','Safari 长页面滚动','compact-scroll')]:
        row=cal[kind]['results']
        c,h=row['control'],row['hardware']
        cross.append(f"| {link(title,new/(stem+'-result.json'))} | {c[row['metric']]:.2f} → {h[row['metric']]:.2f} | {row['fps_gain_pct']:+.2f}% | {c['p95_ms']:.1f} → {h['p95_ms']:.1f} |")
    cross='\n'.join(cross)
    gate=json.loads((new/'panel/gate.json').read_bytes())
    response=gate['history'][-1]
    assert gate['attempts']==1 and response['phase']=='desktop'
    patch=ops/'txn-render/compact.diff'
    return f"""
## 小窗口：另外一条实测路径

平衡版在计算器拖动中回退了 3.42%。为减少小窗口频繁往返，增加 **compact**，保留平衡版为默认。以下命令复现小窗口固定策略；不要把它和动态学习或额外的 GPU 显示处理混为一谈。

~~~powershell
.\\WSM-MetalD3D.cmd --preset compact --renderer hardware
~~~

- {link('最终八组交叉记录',new/'compact-final-result.json')}：A 是无形状采样的原软件分支，B 使用与 compact 固定模式相同的 ARM64 插件、5 条规则和 126 个程序。在同一桌面 ABBA BAAB，各 {a['rounds']} 轮。按计算器标题栏真实移动计算：**{a['motion_fps']:.2f} → {b['motion_fps']:.2f} FPS（{comp['fps_gain_pct']:+.2f}%）**；帧间隔 P95 {a['p95_ms']:.1f} → {b['p95_ms']:.1f} 毫秒。不是同一次启动的两个预设之间的直接百分比。每个 B 轮次核对硬件计数与队列时间递增，A 没有活动的 GPU 绘制状态。上一会话只完成 7 组，没有混入最终统计。{link('应用画面',new/'bench/compact-final-2-b-after.png')} · {link('本轮日志',new/'render.log')}。
- {link('较早的五规则原型',first/'lean-five-result.json')} 对软件为 {pilot['fps_gain_pct']:+.2f}%。另一次 {link('两种硬件策略直接切换',first/'lean-paired-result.json')}，五规则原型相对较宽的固定规则，平均变化 {paired['fps_gain_pct']:+.2f}%，但 P95 从 {paired['control']['p95_ms']:.1f} 升至 {paired['hardware']['p95_ms']:.1f} 毫秒；含重新载入插件的瞬间，初始状态有缺失。这两项均不代替独立复测。
- 处理多级纹理时，先确认取样全部使用同一个显式 LOD，再检查绑定时的实际级别、过滤、偏移和别名。只复制所用层级；无法证明时保留原视图，遇到未处理的重叠则回退。特定缩小绘制单独启动的最小面积是 2,048 像素。{link('影子验证 rev 8',first/'render.log')} 中 {cal['samples']} 次对照，像素通道最大差 {cal['max_error']}/255，无 GPU 回写。已重放的 126 份 DXIL 不变，仅一份绑定计划增加了层级元数据。{link('分支补丁',patch)} · {link('新分支的测试',ops/'txn-render/COMPACT-TESTS.txt')}。
- 如果不加 --renderer hardware，compact 也会学习新着色器。像素资格和启动成本分开判定。四个近期样本中至少三个显示较小的纹理绘制明显慢于软件时，优先合批，不单独启动，并继续周期性检查。实际影响需按场景衡量。

同一个新会话继续使用 5 条规则的固定模式，未更换显示方式或启用动态程序。下表每个场景各四组，每组两轮。基线是该场景对应的 A 组，请不要用上面平衡版会话的绝对帧率计算提速。

| 场景 | 软件 → compact（FPS） | 变化 | P95（毫秒） |
| --- | ---: | ---: | ---: |
{cross}

### GPU 绘制和 GPU 传图同时运行

{link('独立运行状态',current/'status.json')} 使用 --preset compact --demo --scanout adreno，未开启固定模式。{link('渲染计数',current/'panel/metal-state.json')}：{m['taken']:,} 次 D3D12 实际绘制，其中动态 {m['dynamic']:,} 次；另有 {m['memo']:,} 次图层复用、{m['software']:,} 次软件绘制；{m['errors']} 个渲染错误。{link('D3D12 传图',current/'panel/scanout.jsonl')} 共 {scan['submits']:,} 次提交，{scan['errors']} 个错误。两条队列各自核验，不把显示后处理算成应用绘制。收窄取样层级 {dual['narrowed']:,} 次，避免重复写空描述符对 {dual['reuse']:,} 次；这些数字都不是帧率。{link('光照程序回报',current/'panel/scene.jsonl')} · {link('三角形读回',current/'panel/webgl.jsonl')} · {link('归档索引',src)}。

{link('端到端观察',current/'browser/browser-report.json')} 中 {dual['viewer_ms']/1000:.3f} 秒、{dual['visible']}/{dual['visible']} 次可见，序号倒退 0。{link('局部更新对完整图像',current/'browser/delta-check.json')}：Finder、菜单、侧栏、输入、返回五组同序号像素比较均为零差异。这是传图一致性测试，不代表所有 GPU 着色结果都与 CPU 相同。{link('光照场景画面',current/'bench/dual-light-after.png')} · {link('计算器',current/'browser/dual-calc-sum.png')}。

### 恢复到上次打开的应用

重启恢复计算器或 Safari 时，活动菜单不是 Finder，鼠标还可能遮挡图标。原始识别在两次测试里未确认桌面，均以状态 2 结束并核对原始基线。修订后除了原有检查，还要求三个固定图标中至少两个匹配、不是登录页，且运行中的 Finder、Dock、WindowServer 三项齐全。未修改认证或凭据。{link('实机门控记录',new/'panel/gate.json')} 在第 {response['seq']} 帧确认已登录的桌面，只提交一次正常输入。{link('恢复画面',new/'browser/after-recovery.jpg')}。

相同图片和进程输入下，BASELINE 漏判应用前台桌面 → MODIFIED 正确识别 → ROLLBACK 重现漏判，三次测试命令均返回 0；登录画面和进程不全始终未判为桌面。{link('修改文件',ops/'autologin.py')} · {link('补丁',recovery/'autologin.diff')} · {link('核验日志',recovery/'VERIFICATION.txt')} · {link('回滚脚本',recovery/'ROLLBACK.sh')} · {link('当前包检查',recovery/'RELEASE-CHECKS.txt')}。
"""
