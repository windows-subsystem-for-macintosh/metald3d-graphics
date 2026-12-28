#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
from verify_g5 import ROOT,LOG,WORK,GL,APP,analyze,sha
import re
def link(title,p):
    assert p.exists(),p
    return f'[{title}](D:/WSM/{p.relative_to(ROOT).as_posix()})'
s=analyze()
rows=[]
for result,label,folder,stem in zip(s['ab'],['Finder 窗口拖动','Safari 长页面滚动','Safari WebGL 2 光照场景'],[WORK,WORK,GL],['drag','web','field']):
    a,b=result['control'],result['hardware']
    k=result['metric']
    rows.append(f"| {link(label,folder/(stem+'-quad-result.json'))} | {a['rounds']} | {a[k]:.2f} → {b[k]:.2f} | +{result['fps_gain_pct']:.2f}% | {a['p95_ms']:.1f} → {b['p95_ms']:.1f} |")
tab='\n'.join(rows)
src=ROOT/'MetalD3D'
op=ROOT/'gpu-ops/g3'
def proofs(v,d,file,diff):
    base=op/v
    return ' · '.join(link(k,p) for k,p in [('改动文件',base/file),('补丁',base/d/diff),('逐项核验',base/d/'VERIFICATION.txt'),('回滚',base/d/'ROLLBACK.sh')])
t=s['production'];m=t['metal']
body=f"""# WSM × MetalD3D · G5 实机验收

**结论：真实绘制已接通，仍是混合后端。** 不是给显示输出换个名称。三个交叉测试都保留 CPU JPEG 显示路径，在同一会话内只切换绘制后端。未证明所有应用都提速，也未达到稳定 24 或 60 FPS。

{link('启动 WSM-MetalD3D.cmd',ROOT/'WSM-MetalD3D.cmd')} · {link('源代码',src/'README.md')} · {link('接口及构建说明',src/'docs/WSM.md')} · {link('校验过的原始记录索引',LOG/'MetalD3D-G5-evidence.json')} · {link('可重跑核验程序',op/'v25/verify_g5.py')}

## 如何使用

- 在已经配好测试环境的开发机双击 WSM-MetalD3D.cmd，保持终端开启，按提示打开 http://127.0.0.1:18081/ 。脚本使用专用测试卷和原有正常 HID 自动登录。加 `--manual` 改为手动登录。Ctrl+C 请求结束本次会话并回收日志；上限 30 分钟。
- 默认 `--renderer adaptive --scanout legacy --hz 24 --workers 6`。这里的 legacy 指 CPU 传图，**不是**关闭 GPU 绘制。页面顶栏显示 GPU 累计绘制次数；悬停可查看软件绘制及提交次数。命令条数不是画面帧数。
- `--renderer hardware` 只用本机已验证的预编译组合；`--renderer reference` 用原容器 Lavapipe 对照；`--renderer verify` 比对 GPU 与软件但只让软件结果上屏；`--check` 只校验打包。旧的 {link('WSM-Finder.cmd',ROOT/'WSM-Finder.cmd')} 与 {link('WSM-Adreno.cmd',ROOT/'WSM-Adreno.cmd')} 不变。
- 免编译 ZIP 是之前的离屏测试，不是本次 WSM 入口。私有运行时着色器缓存留在本地，不随 Git 发布。

## 相同输入、同一桌面内切换

MateBook E Go，DXCore 报告 Qualcomm(R) Adreno(TM) 8cx Gen 3，硬件标志 1，队列计时 19,200,000 Hz。1280×800、1× 界面、24 Hz 刷新上限、6 个软件线程。A 为同一队列关闭接管，B 为启用接管，按 A → B → B → A 依次执行，重置、重新载入和预热不计入计时区间。

| 负载（点击查看逐组记录） | 每种模式轮数 | 可见 FPS：A → B | 相对变化 | 帧间隔 P95：A → B，毫秒 |
|---|---:|---:|---:|---:|
{tab}

窗口每轮拖动 6 秒，以查看器实际接收的帧计；若严格只计窗口位置发生变化的帧，则为 10.35 → 11.78 FPS。滚动每轮 6 秒，发送约 144 次真实滚轮输入，观察卡片色带是否发生有效变化。页面动画每次统计中间 10 秒真实可见内容变化，并非 JavaScript 回调率。三项分别在 WSM 虚拟机内操作 Finder 和 Safari，不把宿主 Chromium 当作客体 Safari。交叉实测不能抵消所有温度、缓存及调度噪声，不以其他轮次的峰值外推。

初版每次整屏往返，拖动从 12.98 降到 11.88 FPS；调整为裁剪区回写、连续绘制合并、纹理逐字节核对后复用，再做以上交叉测试。开始时还发现滚轮方向相反，整段单位脉冲约 1.1 秒即撞到页底，故统一为比例滚动再进行比较。{link('排错与排除记录',op/'v25/txn-render/WORKLOG.md')}

## 为什么能确认是绘制接管

1. 保留 Reims、metal2vulkan、SPIR-V 和 Vulkan 命令前端。MetalD3D 在真实队列上根据特化后的 Mesa NIR、顶点、常量、纹理与实际渲染目标生成 HLSL / DXIL。对接管的绘制不再调用原 CPU 光栅化；D3D12 fence 完成以后再把结果写回应用实际使用的渲染目标。未支持的部分仍交给软件。
2. 另做了一次仅允许 Safari WebGL 三角形程序上 GPU 的隔离试验。560×340，12 次切换前参考比较全图零差异。随后 277 次绘制、831 个顶点、277 次 D3D12 提交；网页自身读回中心 RGBA (23,211,175,255) 和背景 (18,38,65,255)，GL 错误 0。网页记录 275 次动画回调，另含开始与结束绘制。{link('GPU 日志（rev=2）',GL/'render.log')} · {link('WebKit 原始回读',GL/'panel/webgl.jsonl')} · {link('画面',GL/'browser/webgl-hardware-motion.jpg')}
3. 对未预装的 896×448、24 光源程序，用 MateBook 本机 ARM64 编译器按需编译。实际耗时 552.61 毫秒（不是每帧开销）。先核对 4 次且必须有非空绘制，再启用，后续抽检。光照程序已观察的逐通道最大差值 1/255。{link('编译请求',GL/'live-compiler.jsonl')} · {link('客体帧记录',GL/'panel/scene.jsonl')} · {link('结果',GL/'browser/lights-adaptive.jpg')}
4. 不是所有硬件采样都与软件逐位一致。单独评估的 8× 各向异性背景样本，平均绝对通道差最大 {s['sampler']['max_mae']:.3f}/255，单通道极值 {s['sampler']['max_delta']}/255，超过 8 的像素最多 {s['sampler']['max_gt8']}/1,024,000。它属于单独核准的静态路径，不是新程序小于等于 2 的自动准入。{link('原始对照 rev=1',WORK/'render.log')}

## 正式启动器复验（独立运行，不与交叉测试合并计数）

- {link('会话状态',APP/'status.json')}：约 {t['warmup_ms']/1000:.1f} 秒进入桌面（复用过本机编译缓存）。自动输入一次，进程和编译器正常退出，已检查原始基线，未保留无人看管的会话。首次冷编译要久得多。
- {link('渲染快照',APP/'panel/metal-state.json')}：观测到 {m['opportunities']:,} 次直接或索引绘制，其中 {m['taken']:,} 次交给 GPU（按条数约 {t['rate']:.1f}%），其余 {m['software']:,} 次软件完成。{m['submits']:,} 次硬件提交，{m['checks']} 次影子比较，{m['learned']} 个动态状态通过，动态接管 {m['dynamic']:,} 次，提交错误为 0。不能把条数占比当成像素或耗时占比。{link('编译器日志',APP/'live-compiler.jsonl')} 中 7 个入口编译成功、4 个请求未通过或超预算，仍走软件。
- {link('连续显示',APP/'browser/browser-report.json')}：持续 {t['browser_seconds']:.1f} 秒，{t['visible']}/{t['visible']} 个浏览器样本可见，网页错误 0，帧序号回退 0。{link('桌面侧',APP/'continuity.json')} 702.1 秒 / 1374 轮采样，无坏样本。静止画面不会重复发送。空闲后 {link('右键',APP/'browser/idle-menu.png')} 与 {link('Esc',APP/'browser/idle-return.png')} 仍响应。
- 独立 {link('12 次侧栏点击',APP/'bench/prod-click12.json')} 输入至可见变化中位数 254.7 毫秒，P95 280.1 毫秒，仍有明显操作延迟，未宣称延迟问题已解决。{link('计算器 123+77=200',WORK/'browser/calc-200-state.jpg')} 只证明交互及画面可用，不代表计算器本身已完成性能对照。
- {link('正式运行光照画面',APP/'bench/prod-light-warm-after.png')} · {link('浏览器滚动画面',APP/'bench/prod-scroll-after.png')} · {link('正式 GPU 日志',APP/'render.log')}。

## 可回退与限制

- G5 的 runner.py / build()、boot()、main()：相同模拟输入的原版无 WSM_RENDERER → 修改版 adaptive → 回滚后再次无该字段，退出码都为 0，回滚副本 SHA-256 与原件相同，重新应用补丁与修改版相同。文件级脚本只对副本使用，不回滚整个安装。{proofs('v25','txn-render','runner.py','runner.diff')}
- G4 的 v24 角色保留：ring=0 → ring=1 → ring=0，模拟启动均返回 0。{proofs('v24','txn-gpu','runner.py','runner.diff')}
- v22 的启动输入：默认不传实验账号输入 → 正常自动登录（手动模式不传）→ 恢复不传。{proofs('v22','txn-auto','launch_wsl.py','launch.diff')}
- v15 的换行修复：check 补丁失败 1 → 通过 0 → 回滚重现 1。{proofs('v15','txn-lf','launch_wsl.py','launch.diff')}
- 不覆盖通用计算管线、任意反馈读、多重采样、深度模板及全部应用。应用的布局、脚本和输入系统也不会因替换部分渲染而全部变成 GPU 工作。实际效果依应用和场景而变。

构建参考：[Mesa 25.2.8](https://archive.mesa3d.org/mesa-25.2.8.tar.xz) 以及 [微软 DXC 发行包](https://www.nuget.org/packages/Microsoft.Direct3D.DXC/1.10.2611.19)。本机使用的三个 ARM64 文件均核对了微软数字签名和 SHA-256，仅在用户 WSM 工具目录内使用。
"""
out=LOG/'MetalD3D-WSM-G5.md'
if out.exists():assert out.read_text()==body
else:out.write_text(body)
items=re.findall(r'\]\(D:/WSM/([^)]+)\)',out.read_text())
assert len(items)>30 and all((ROOT/x).exists() for x in items)
print(out,len(items),sha(out))
