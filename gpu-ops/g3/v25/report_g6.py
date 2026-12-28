#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local Markdown report. No URLs to VM endpoints or program binaries are published."""
from pathlib import Path
import json,re
import verify_g6 as v
from verify_g6 import ROOT, LOG, MAIN, DEV, RB, RELEASE

OPS=Path(__file__).resolve().parent
DEST=LOG/'MetalD3D-WSM.md'
refs=set()
def link(title,path):
    p=path.resolve(strict=True)
    assert p.is_relative_to(ROOT) and p.is_file() and p.stat().st_size
    refs.add(p)
    return f'[{title}](D:/WSM/{p.relative_to(ROOT).as_posix()})'


def table(items):
    labels={'scene':'Safari WebGL 2 · 24 光源','scroll':'Safari 卡片滚动','drag':'Finder 窗口拖动',
            'calculator':'计算器窗口移动','click':'Finder 侧栏点击'}
    result=['| 项目 / 逐组记录 | A → B | 相对变化 | P95 间隔或延迟（毫秒） | B 组 GPU 绘制 |',
            '| --- | ---: | ---: | ---: | ---: |']
    for item in items:
        k=item['kind'];stem=item['stem'];q=item['metrics']
        control=link('开关',RELEASE/(stem+'-control.jsonl'))
        taken=sum(x['delta']['taken'] for x in item['counts'])
        assert taken>0
        if k=='click':
            a,b=q['a'],q['b']
            title=labels[k]
            rates=f"{a['p50_ms']:.1f} → {b['p50_ms']:.1f} ms"
            gain=100*(b['p50_ms']/a['p50_ms']-1)
        else:
            title=link(labels[k],RELEASE/(stem+'-result.json'))
            a,b=q['control'],q['hardware']
            rates=f"{a[q['metric']]:.2f} → {b[q['metric']]:.2f} FPS"
            gain=q['fps_gain_pct']
        result.append(f"| {title} · {control} | {rates} | {gain:+.2f}% | {a['p95_ms']:.1f} → {b['p95_ms']:.1f} | {taken:,} |")
    return '\n'.join(result)


def render(doc):
    p=doc['production'];gpu=p['snap'];lab=doc['experimental'];rb=doc['renderbox']
    benchmark=doc['benchmark']
    totals=doc['sustained']
    trace=totals[0]['stable_shape_log']
    assert all(x['stable_shape_log']==trace for x in totals)
    strict=next(t['metrics'] for t in totals if t['kind']=='drag')
    sc=next(t['metrics'] for t in totals if t['kind']=='scroll')
    blocks=len(totals[0]['counts'])
    guide=link('启动和复测',OPS/'README-MetalD3D.md')
    source=ROOT/'MetalD3D'
    old=OPS.parent/'v24'
    txn=OPS/'txn-render'
    return f"""# WSM × MetalD3D · Adreno 实机绘制与端到端验证

**在 WSM 实际执行绘制的队列中启用了 Adreno D3D12。** 这是按绘制选择的混合后端，既不是给最终截图换颜色，也不是给所有应用强制打开一个开关。软件后备、图层复用和新 GPU 提交分别计数。下列结论只适用于已实测场景。

{link('启动器',ROOT/'WSM-MetalD3D.cmd')} · {guide} · {link('核心仓库',source/'README.md')} · {link('技术文档',source/'docs/WSM.md')} · {link('Git bundle',LOG/'MetalD3D-WSM.bundle')} · {link('逐文件证据索引',LOG/'MetalD3D-G6-evidence.json')}

## 直接使用

从 D:/WSM 双击 WSM-MetalD3D.cmd 或运行下列命令。第二行只在另一个终端中观察已经运行的会话：

~~~powershell
.\\WSM-MetalD3D.cmd --demo
.\\WSM-MetalD3D.cmd --stats 15
~~~

保持第一窗口开启，宿主查看器 http://127.0.0.1:18081/ 。在这张桌面中打开 **Safari**，访问 http://127.0.0.1:8789/ 看 WebGL 2 光照；8787 和 8788 分别为滚动和三角形像素检查。日常使用不需要 --demo。默认使用原有专用测试卷和正常自动输入；--manual 手动登录。按 Ctrl+C 等待校验退出，单次上限 30 分钟。

默认 balanced + adaptive，--preset core 用早期规则，--renderer hardware 不启用新程序编译，--renderer reference 在下一次启动时使用容器原软件驱动。--renderer verify 仅作对照，软件结果上屏。legacy 仅表示保留 CPU 编码发送。没有修改主机显卡驱动，也没有重写原卷。

## 交付版本 · 同一桌面内的稳态对照

设备实际报告 Qualcomm(R) Adreno(TM) 8cx Gen 3，DXCore 硬件标志 1，D3D12 队列计时频率 {gpu['frequency']:,} Hz。1280×800，界面 1×，刷新上限 24 Hz，6 个软件工作线程，始终使用 CPU JPEG 整帧输出。在同一台电脑、同一次启动和同一个应用窗口内切换。A 在命令缓冲区边界关闭队列插件，仅原软件分支绘制；B 恢复交付的自适应后端。A 不等同于重启后卸掉整个适配器。

{table(totals)}

- 帧率越高越好，间隔和点击延迟越低越好。Finder 每侧 {strict['control']['rounds']} 轮、每轮 6 秒，按查看器收帧统计；更严格地只数确有位移的帧为 {strict['control']['motion_fps']:.2f} → {strict['hardware']['motion_fps']:.2f} FPS。计算器只数可跟踪的标题栏按钮位移；这项验证另一应用的窗口合成，不意味着其数学计算由 GPU 执行。
- 滚动每侧 {sc['control']['rounds']} 轮，按真实滚轮输入下内容色带的明显变化计。WebGL 每侧两轮，统计实际画面连续变化的中间 10 秒，并非网页 requestAnimationFrame 数。点击每侧 20 次，在输入事件到侧栏高亮变更间计时。不可用不同应用的数字互相换算。
- Finder 和滚动各 {blocks} 组（ABBA BAAB），其他项目各四组交叉。每组都验证 CPU 期间 GPU 原子计数不动、启用后提交与时间戳递增，且两边的库、策略和桌面不变。最右列含一次脚本的准备、复位与系统绘制，因此不能按该列计算应用内单帧开销。{link('测量代码',OPS/'bench_release.cjs')} · {link('队列控制',OPS/'switch_release.py')} · {link('原始硬件日志',RELEASE/'render.log')}
- 本组是在调试形状采样达到上限后才开始；每个开关两侧的日志都保持 {trace[0]:,} 行 / {trace[1]:,} 字节。温度、系统调度和应用缓存仍会波动，这不是置信区间或通用帧率承诺。{link('测试会话状态',RELEASE/'status.json')} · {link('连续性',RELEASE/'continuity.json')}。会话运行期间可读 {link('计数器样本',RELEASE/'monitor-stats.txt')}。

## 正常启动器独立复验

未开启开关测试的单独一次 --demo：{p['startup_ms']/1000:.1f} 秒到达 Finder（复用编译缓存），浏览器 {p['elapsed_ms']/1000:.3f} 秒内 {p['visible']}/{p['visible']} 次采样可见，JS 错误 0，序号倒退 0；面板 {p['desktop_s']:.3f} 秒内 {p['polls']:,} 次采样，无坏样本。静止画面不重复传输。空闲后右键、Esc 均能唤起新画面，侧栏点击和键盘输入可用。{link('浏览器连续性',MAIN/'browser/browser-report.json')} · {link('面板',MAIN/'continuity.json')} · {link('按键计算结果 200',MAIN/'browser/final-sum.png')} · {link('空闲后右键',MAIN/'browser/idle-menu.png')} · {link('Esc 返回',MAIN/'browser/idle-return.png')}。

- {link('绘制计数',MAIN/'panel/metal-state.json')}：{gpu['opportunities']:,} 条直接或索引绘制，{gpu['taken']:,} 条 D3D12 实际完成并回写（按条数 {p['ratio']:.2f}%），{gpu['memo']:,} 条复用已完成的小图层，{gpu['software']:,} 条软件完成。合计严格相等，不能当作像素比例或 GPU 利用率。{gpu['submits']:,} 次提交含参考测试，{gpu['checks']} 次动态对照、{gpu['learned']} 个状态获准，其中 {gpu['dynamic']:,} 条动态接管已计入硬件列。渲染错误 {gpu['errors']}。{link('退出和基线检查',MAIN/'status.json')}。
- {link('光照实际画面',MAIN/'bench/final-light-after.png')} · {link('滚动画面',MAIN/'bench/final-scroll-after.png')} · {link('Finder 窗口',MAIN/'bench/final-drag-after.png')}。上述可见样本是一次持续运行，不混进交叉试验。
- {link('本机编译日志',MAIN/'live-compiler.jsonl')} 中命中 {p['cached']} 个变体，另有 {p['refused']} 个请求拒绝，保留软件执行。24 光源请求前次编译一个新片元程序花 {rb['light']['ms']:.2f} ms，这次双阶段命中缓存共 {p['light']['ms']:.2f} ms；这是不同启动中的请求时间，不是帧耗时。仍须重新核验。{p['valid_light_samples']} 行完整光照对照的最大通道差 {p['max_observed_light_delta']}/255，另有 {p['incomplete_light_rows']} 行 stderr 交叉而不完整，不假定为零。{link('原始日志',MAIN/'render.log')}。
- 单独 --renderbox-gpu 会话中硬件完成 {rb['snap']['taken']:,} 条，{link('计算器',RB/'browser/rb-calc-sum.png')} 可操作，但没有证明所有 SwiftUI 应用都兼容，所以不是默认。{link('该次状态',RB/'status.json')}。
"""

def details(doc):
    dev=doc['experimental']
    src=doc['components']
    lib=ROOT/'MetalD3D'
    txn=OPS/'txn-render'
    prev=OPS.parent/'v24'
    return f"""
## 证据链和适用边界

WSM 保留 Reims、metal2vulkan、SPIR-V 和 Vulkan 前端。{link('命令入口',lib/'runtime/wsm/md_draw.inc')} 截取真实顶点、常量、纹理与剪裁状态。{link('翻译器',lib/'src/metald3d/wsm/compile.py')} 将特化后的 Mesa NIR 生成 HLSL 与绑定计划，设备本地 DXC 编译为 DXIL。{link('D3D12 队列',lib/'runtime/wsm/gpu.hpp')} 在实际 Adreno 上调用 DrawInstanced。fence 完成后把裁剪结果写入 WSM 的目标；对应软件调用被跳过。未知格式、危险依赖及未验证程序保持原路径。不是 Windows 原生 Vulkan ICD，也不是逆向调用 D3DMetal。

{link('前一轮隔离验证',LOG/'MetalD3D-WSM-G5.md')} 只允许一个来自客体 Safari 的 WebGL 2 三角形程序接管：12 次全图比较零差异，随后 277 条真实 GPU draw，831 个顶点、277 次提交。{link('本轮网页回读',MAIN/'panel/webgl.jsonl')} 仍为中心 (23, 211, 175, 255)、背景 (18, 38, 65, 255)，错误 0。网页自身读回与 GPU 计数是两类证据，均非宿主独立回放。

- 多段提交：{link('调度器',lib/'runtime/wsm/scheduling.hpp')} 以读写字节区间、mip 和容量判断冲突。地址、尺寸、格式、行距都吻合才能在 GPU 直接串接。已知变换才做保守投影裁剪。{link('小图层',lib/'runtime/wsm/memo.hpp')} 仅对静态、已完成、独立图层逐字节比较相关输入，动态管线不复用结果。缓存和用户编译产物不入 Git。
- 新管线默认至少对照四次、至少两次非空，单通道差不超过 2/255；生效后每 256 次复查，超差停用。抽样不等于所有输入都被证明逐位一致。{link('分组影子审计',DEV/'render.log')} 的 rev=8 测得 {dev['samples']} 张表面、{dev['submits']} 次提交，其中 {dev['surfaces_in_groups']} 张同批，最大一批 {dev['max_group']} 张，单通道最大差 {dev['max_delta']}/255；审计时 GPU 不回写。早期单独审查的静态各向异性采样最高达 16/255。
- 接管越多并不一定越快。试过的 25 条规则版本在其末次快照中接管 {dev['wide']['gpu']:,}/{dev['wide']['draws']:,} 条，但{link('滚动样本',DEV/'bench/wide4.json')}只有 {dev['wide']['fps']:.2f} FPS。当前选 11 条预校准规则加按需编译，不把所有小绘制强行往返 GPU。受支持的是部分单采样 BGRA8 / RGBA8 三角形路径，不涵盖全部计算、深度模板、多附件、反馈读写、MSAA 和任意应用。
- 显示传输、脚本、排版、输入分发以及软件绘制仍消耗 CPU，不能保证任意浏览器页面或应用都加速。帧率、尾部卡顿和点击延时分开看。

## 探索性数据，不与稳态结果相加

同一正式包刚启动时也做了以下交叉测量。此时关闭插件的分支还可能在写形状记录，可能影响对照，不拿这段数据当最终提速结论。

{table(doc['initial'])}

更早的静态策略原型在 {link('Finder 拖动',DEV/'fused-drag-result.json')} 中约 +20.10%，在 {link('Safari 滚动',DEV/'fused-web-result.json')} 中约 +18.27%。与较窄 GPU 策略比较的 {link('Finder',DEV/'chain-drag-result.json')} 近乎持平，{link('滚动',DEV/'chain-quad-result.json')} 约 +9.15%。原型不是当前动态包。{link('调试、排除项目和纠正过程',txn/'WORKLOG.md')}。

## 构建、证据与回滚

- 本地核心仓库版本 {src['source']}。独立完整 Git bundle 可克隆；WSM 启动集成在本机 gpu-ops/g3/v25 目录，不包含在独立回放包。设备验证用的缓存不应公开。本机 36 项核心测试（含绑定 VM 和调度）、原有 46 项 WSM 测试及 20 项集成测试通过。{link('复核程序',OPS/'verify_g6.py')} · {link('打包检查',txn/'RELEASE-CHECKS.txt')}。在 v25 目录运行 python3 -B verify_g6.py 复核本机归档。
- 基于 [Mesa 25.2.8](https://archive.mesa3d.org/mesa-25.2.8.tar.xz) 在独立目录从头重建桥接器，并在设备 ARM64 上另外重编图形插件；两者均与部署包逐字节相同。编译工具取自 [微软 DXC](https://www.nuget.org/packages/Microsoft.Direct3D.DXC/1.10.2611.19)，使用用户目录，不注册系统服务。
- 交付桥接器 SHA-256：{src['adapter']}；图形插件：{src['plugin']}；本机缓存清单：{src['manifest']}；Git bundle：{src['bundle_sha256']}。
- v25 runner.py 的 build / boot / main：同一模拟输入，BASELINE 不传 WSM_RENDERER → MODIFIED 为 adaptive → ROLLBACK 重新不传。三次退出 0；回滚的独立副本哈希与原版一致，重新应用补丁即为修改版。{link('修改版',OPS/'runner.py')} · {link('补丁',txn/'runner.diff')} · {link('验证',txn/'VERIFICATION.txt')} · {link('回滚脚本',txn/'ROLLBACK.sh')}。文件级脚本仅对指定的测试副本使用；运行级切回软件请直接用 --renderer reference。
- v24 原有角色复查：ring 0 → 1 → 0，三次均返回 0。{link('修改版',prev/'runner.py')} · {link('补丁',prev/'txn-gpu/runner.diff')} · {link('验证',prev/'txn-gpu/VERIFICATION.txt')} · {link('回滚',prev/'txn-gpu/ROLLBACK.sh')}。更早自动输入、换行修复见 G5 记录。
"""


if __name__=='__main__':
    doc=json.loads((LOG/'MetalD3D-G6-evidence.json').read_bytes())
    import report_compact
    data=render(doc)+report_compact.section(ROOT,OPS,LOG,link)+details(doc)
    assert len(refs)>=40
    if DEST.exists():assert DEST.read_text()==data
    else:DEST.write_text(data)
    assert DEST.read_text()==data
    print(DEST,len(refs),'local links re-opened',v.sha(DEST))
