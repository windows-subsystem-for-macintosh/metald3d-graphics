#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate the dated WSM G4 experiment record from the retained benchmark files."""

import hashlib
import json
import re

import summary

LOG = summary.root
ROOT = LOG.parent
cur = LOG / "wsm-g3-v24-20261227-023305-ba9db0"


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def absolute(path):
    return "D:/WSM/" + str(path.relative_to(ROOT))


def link(label, path):
    assert path.exists(), path
    return f"[{label}]({absolute(path)})"


def roles(rev, subdir, modified, delta):
    root = ROOT / "gpu-ops" / "g3" / rev
    paths = [root / modified] + [
        root / subdir / x for x in (delta, "VERIFICATION.txt", "ROLLBACK.sh")
    ]
    print("#### " + rev)
    print()
    for label, p in zip(
        ("MODIFIED_FILE", "DIFF_FILE", "VERIFICATION", "ROLLBACK"), paths
    ):
        print(f"- {label} · {link(absolute(p), p)} · SHA-256 `{digest(p)}`")
    print()


def bench(label):
    (path,) = LOG.glob("wsm-g3-v2*/bench/" + label + ".json")
    info = summary.parse(path)
    data = read(path)
    assert info and not data["errors"] and len(data["rounds"]) == 3
    assert info["frames"] > 0
    title = link(label, path)

    def change(k):
        return sum(int(r["final"][k]) - int(r["init"][k]) for r in data["rounds"])

    if all("init" in r for r in data["rounds"]):
        count = change("full") + change("patches")
        assert count == info["frames"]
        load = change("bytes") / 1024 / count
        info["kib"] = load
        payload = f"{load:.2f}"
    else:
        payload = "—"
    clicks = path.parent / (
        "baseline-click2.json" if label == "v22" else label + "-click.json"
    )
    timing = "—"
    if clicks.is_file():
        c = read(clicks)["latency"]
        assert c["n"] == 12
        timing = link(str(c["p50"]) + " / " + str(c["p95"]), clicks)
    gpu = info.get("gpu", {})
    assert not gpu.get("errors")
    print(
        f"| {title} | {info['frames']} | {info['fps']:.2f} | {info['p50']} / {info['p95']} | {timing} | {payload} | {gpu.get('submits', '—')} |"
    )
    return info


def report():
    print("""# MetalD3D 与 WSM · MateBook E Go 实测

本地时间 2026-12-27（UTC+8）。本次有两项独立成果：**MetalD3D 已跑通测试库的 Metal 着色器回放；WSM 已能将桌面输出处理交给 Adreno**。前者还未接管后者的 Metal 命令流。

## 1 · 可交付的独立仓库

[仓库说明](D:/WSM/MetalD3D/README.md) · [完整 Git bundle](D:/WSM/wsm-logs/MetalD3D.bundle) · [Windows ARM64 原生 ZIP](D:/WSM/wsm-logs/MetalD3D-win-arm64.zip) · [原生包三轮验证](D:/WSM/wsm-logs/MetalD3D-replay-0cd2934-arm64.txt) · [Windows x64 ZIP](D:/WSM/wsm-logs/MetalD3D-win-x64.zip) · [免编译包实机复测](D:/WSM/wsm-logs/MetalD3D-replay-62b66e3-windows.txt)

- main = 0cd2934，独立 Git 历史，无外部远端。恢复示例：`git clone D:/WSM/wsm-logs/MetalD3D.bundle D:/WSM/MetalD3D-copy`（目标应不存在）。ZIP 全部解压后打开 Run-Adreno.cmd。命令行免暂停用 `Run-Adreno.cmd --batch`。
- 项目 G2 测试库 MTLB → AIR → LLVM IR → HLSL → DXIL → D3D12。5 个计算、6 个顶点、12 个片元入口均已翻译。回放器构建已知命令与参考数据。并非逆序调用 Apple D3DMetal，也没有复制系统着色器。
- [Windows ARM64 原生](D:/WSM/MetalD3D/evidence/adreno-windows-arm64.txt)、[ARM64 WSL](D:/WSM/MetalD3D/evidence/adreno.txt) 与 [Windows x64](D:/WSM/MetalD3D/evidence/adreno-windows-x64.txt) 各 23 次提交、23 项比较无错误，非计时结果一致。Windows on Arm 的 x64 进程不是原生 ARM64。包含纹理、三附件、4× MSAA；受限于 [已测语义](D:/WSM/MetalD3D/docs/WSM.md)，不等同于任意 Metal 应用。GPU 时间戳不是桌面 FPS。
- 全新克隆 0cd2934 后，20 项测试通过。用同一份 G2 输入翻译 23 个入口、DXC 重编译、clang-cl 重建 Windows ARM64 EXE，重新打包的 ZIP 与交付版逐字节相同。实机检查 87 个文件并读取 PE 架构 0xAA64，原生包连续 3 轮共 69 项比较全部通过。指定不存在的适配器明确拒绝并退出 1，不以软件设备代替。
- x64 免编译包保留首次验证的 62b66e3 版，83 个文件校验通过，启动器退出 0。[对应历史 Git 包](D:/WSM/wsm-logs/MetalD3D-62b66e3.bundle)。MateBook 优先选择 ARM64 原生包；两套均为离屏读回测试，不是桌面程序。""")
    for name in ("MetalD3D.bundle", "MetalD3D-win-arm64.zip", "MetalD3D-win-x64.zip"):
        print(f"- {name} SHA-256 `{digest(LOG / name)}`")
    print("""
## 2 · 实时桌面，别把刷新上限当帧率

[WSM-Adreno.cmd](D:/WSM/WSM-Adreno.cmd) 默认 24 Hz 上限、6 个 Lavapipe 工作线程，使用测试环境自动登录。手动加 `--manual`；对照加 `--scanout legacy`。保持终端打开，使用 http://127.0.0.1:18081/ 。[旧入口](D:/WSM/WSM-Finder.cmd) 不变。[运行和构建说明](D:/WSM/gpu-ops/g4/README.md)。

- Metal 绘制仍是 Reims → metal2vulkan → Lavapipe；IOSurface 之后使用带尺寸封印的三槽 memfd、序号、fence 后 ACK。Adreno D3D12 做色彩转换和脏块检测；CPU 做 JPEG，浏览器按区域更新，缺帧回整帧。
- [DXCore 记录](D:/WSM/gpu-ops/g4/evidence/hw.log) 名称 Qualcomm(R) Adreno(TM) 8cx Gen 3，硬件标志 1、FL 12_1、SM 6.2。[本机 Dozen 枚举](D:/WSM/gpu-ops/g4/evidence/vkprops.log) 虽报 Vulkan 1.2.363，但无 BDA、descriptor indexing、int64，[计算探针未建立可用设备](D:/WSM/gpu-ops/g4/evidence/compute.log)。这是本机结果，不能推论所有高通驱动。
- [参考 iDroid](https://github.com/tiann/iDroid/blob/main/gpu/README.md) 的客体/宿主分工及 [UniXNU NativeMetal](https://unixnu.com/drivers/native-metal) 的资源、同步与输出思路。这里走 Windows D3D12，不直接使用其他代际的 PM4 驱动。

三轮真实浏览器拖动；点击为 12 次输入至画面区域变化的测量。毫秒列为中位数 / P95。KiB 是拖动阶段的平均 JPEG 净载荷，不含网络头。后缀 -b 是无额外性能采样的复测。v22 使用原 15 Hz 和不同界面缩放，仅作历史参考。其余 24 Hz 项均为相同 1280×800、1× UI 和 6 线程。

| 记录 | 接收帧 | FPS | 帧间隔 ms | 点击 ms | KiB/帧 | 输出提交 |
|---|---:|---:|---:|---:|---:|---:|""")
    a = {
        k: bench(k)
        for k in (
            "v22",
            "cpu24",
            "legacy24",
            "legacy24-b",
            "ring24",
            "adreno24",
            "adreno24-b",
        )
    }
    gpu, raw, other = a["adreno24-b"], a["legacy24-b"], a["cpu24"]
    print(f"""
相同增量算法下两次带采样的 Adreno 相比 CPU 快 {100 * (a["adreno24"]["fps"] / other["fps"] - 1):.1f}% 至 {100 * (a["ring24"]["fps"] / other["fps"] - 1):.1f}%。但在无额外性能采样的复测中，相比整帧 legacy，Adreno 增量输出**每帧净载荷减少 {100 * (1 - gpu["kib"] / raw["kib"]):.1f}%，帧率低 {100 * (1 - gpu["fps"] / raw["fps"]):.1f}%**。点击 P95 没有一致改善。若优先局域网拖动帧率，使用 legacy；若验证硬件或减小传输量，使用 adreno。这里没有证明完整 GPU 加速或稳定 24 FPS。

[更早的 60 Hz 试验](D:/WSM/wsm-logs/wsm-g3-v23-20261227-015305-6cb398/bench/gpu60.json) 实测只有 8.49 FPS，故没有强提刷新上限。下一处主要工作是将受支持的完整绘制批次及其资源依赖交给新后端，而非继续增加输出轮询频率。
""")
    print("## 3 · 显示与输入验证\n")
    browser = cur / "browser"
    checks = read(browser / "padded-delta-check.json")
    assert (
        not checks["errors"]
        and len(checks["records"]) == 5
        and all(r["any"] == 0 for r in checks["records"])
    )
    print(
        "真实后端配合修正后的本地浏览器代码，桌面、菜单、侧栏、键入、返回这五个状态，增量重建与同帧完整 JPEG 解码的像素差均为 0。测试的是重建一致性，不是与未压缩源逐像素相等。长时观察来自本轮启动时的浏览器页面，另用测试路由仅替换页面 HTML 验证边缘裁切修正，未替换图像或交互。"
    )
    print()
    print(
        " · ".join(
            link(label, browser / name)
            for label, name in [
                ("自动进入", "automatic.png"),
                ("鼠标菜单", "padded-adreno-menu.png"),
                ("键入", "padded-adreno-keys.png"),
                ("返回", "padded-adreno-return.png"),
                ("差分原始记录", "padded-delta-check.json"),
            ]
        )
    )
    print()
    continuity()
    print("""
## 4 · 复核与回滚范围

WSM 通过离线打包检查和 46 个测试（7 共享环、8 FS、8 IPC、13 桌面、10 帧处理）。以下是符号对应的文件级回滚，不代表对整个项目或数据卷的回退。脚本仅用于测试副本，不要传入唯一源码。原版均保留。""")
    print("""
- v24 的 runner.py / boot()：相同模拟启动参数 BASELINE 为 v22、ring=0；MODIFIED 为 WSM_SCANOUT=adreno、WSM_XFER=ring、IDROID_REFRESH=24、LP_NUM_THREADS=6、ring=1；ROLLBACK 恢复 v22、ring=0。三次均退出 0，恢复散列一致、重放 diff 与修改版一致。真实硬件证据见上，不把该模拟当作 GPU 验证。
- v22 的 launch_wsl.py / program()：默认不传实验凭据 → 默认传一次，manual 不传 → 不传。三次退出 0。
- v15 的 WSL 补丁换行：原版 check 补丁失败（1）→ 换行规范化后通过（0）→ 副本恢复后重现失败（1）。""")
    roles("v24", "txn-gpu", "runner.py", "runner.diff")
    roles("v22", "txn-auto", "launch_wsl.py", "launch.diff")
    roles("v15", "txn-lf", "launch_wsl.py", "launch.diff")


def continuity():
    b = cur / "browser"
    watch = read(b / "browser-report.json")
    assert watch["elapsed_ms"] >= 600000 and watch["total"] == watch["displayed"]
    assert not (watch["errors"] or watch["regressions"])
    c = read(cur / "continuity.json")
    assert c["continuous_10min"]
    st = read(cur / "status.json")
    assert (
        st["desktop"]
        and st["login_attempts"] == 1
        and st["stopped"]
        and st["after_verified"]
        and st["exit"] == 0
    )
    sample = st["scanout"]
    g = read(b / "idle-return.json")["after"]["scanout"]
    assert (
        sample["published"] <= g["published"] == c["end_seq"]
        and g["calls"] >= sample["calls"]
    )
    assert (
        sample["submits"] == sample["shared"] == sample["acked"]
        and not sample["errors"]
    )
    assert (
        g["mode"] == "adreno"
        and g["transport"] == "ring"
        and g["calls"] == g["shared"] == g["acked"] == g["submits"] > 0
    )
    assert not g["errors"] and g["tick_freq"] > 0 and g["gpu_ms"] > 0
    assert (cur / "selftest.txt").read_text().count("ADRENO_PASS") == 1
    print(f"""- 实测会话 `{cur.name}`。隔离环境自动登录 1 次，门控记录第 {c["start_seq"]} 帧进入桌面，距监测起点 {c["start_ms"] / 1000:.2f} 秒。桌面后记录 {c["seconds"]:.1f} 秒、{c["polls"]} 轮面板轮询，异常 {c["bad_polls"]}，序号倒退 {c["counter_regressions"]}，主要桌面进程各保持单一 PID。
- 独立浏览器观察 {watch["elapsed_ms"] / 1000:.1f} 秒，{watch["displayed"]}/{watch["total"]} 次采样可见 1280×800，页面异常 0，帧序号回退 0。静止桌面按需更新，最长观测到约 {watch["max_unchanged_ms"] / 1000:.1f} 秒画面不变；不是连续高帧率的声明。
- status.json 收录的是定期写盘的最后一个样本（第 {sample["published"]} 帧，{sample["submits"]} 次提交）。[之后的在线读数](D:/WSM/wsm-logs/wsm-g3-v24-20261227-023305-ba9db0/browser/idle-return.json) 已到第 {g["published"]} 帧，与桌面记录末帧一致。共享、D3D12 提交、ACK 各 {g["submits"]} 次，错误 {g["errors"]}，重连 {g["reconnects"]}，GPU 计时频率 {g["tick_freq"]:,} Hz，平均 {g["gpu_ms"] / g["calls"]:.3f} ms/次（不包括绘制和传输）。会话已正常停止，收尾核验通过。""")
    for name in ("idle-menu", "idle-return"):
        record = read(b / (name + ".json"))
        assert (
            record["actions"]
            and all(x == 204 for x in record["actions"])
            and not record["errors"]
        )
        assert record["after"]["frames"] > record["before"]["frames"]
        print(
            f"- {link(name, b / (name + '.png'))}：连续观察后的输入 {record['operations']}，帧 {record['before']['frames']} → {record['after']['frames']}，HID 返回均为 204。"
        )
    print()
    print(
        " · ".join(
            link(label, path)
            for label, path in [
                ("浏览器观察", b / "browser-report.json"),
                ("末次采样", b / "monitor-5.png"),
                ("连续性记录", cur / "continuity.json"),
                ("GPU 自检", cur / "selftest.txt"),
                ("最终状态", cur / "status.json"),
                ("硬件输出计数", cur / "panel/scanout.jsonl"),
            ]
        )
    )


if __name__ == "__main__":
    import contextlib
    import io

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        report()
    body = buf.getvalue()
    targets = re.findall(r"\]\(D:/WSM/([^)]+)\)", body)
    assert len(targets) > 30
    assert all((ROOT / item).is_file() for item in targets)
    dest = LOG / "WSM-G4-Adreno.md"
    if dest.is_file() and dest.read_text(encoding="utf-8") != body:
        assert (
            digest(dest)
            == "226fbd1fe8495e0ffa7a3211b27d19de5ae015118c9246505147f523d1cdad69"
        )
        old = LOG / "WSM-G4-62b66e3.md"
        with old.open("x", encoding="utf-8") as out:
            out.write(
                dest.read_text(encoding="utf-8").replace(
                    "MetalD3D.bundle", "MetalD3D-62b66e3.bundle"
                )
            )
        updated = LOG / "WSM-G4-0cd2934.staging"
        with updated.open("x", encoding="utf-8") as out:
            out.write(body)
        updated.replace(dest)
    elif not dest.exists():
        with dest.open("x", encoding="utf-8") as out:
            out.write(body)
    assert dest.read_text(encoding="utf-8") == body
    print(absolute(dest), digest(dest), len(targets), "verified links")
