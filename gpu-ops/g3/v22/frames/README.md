# v22 采帧

入口是上一级的 launch_wsl.py，由 runner.py 向隔离容器传入面板脚本和登录模式，不应手动向脚本传入私人凭据。图像与计数同锁，目标为 1280×800。启动画面、候选变化对和实际 Finder 桌面是三个不同判据；优先看 gate.json、desktop.jpg、process.jsonl 及连续采样记录。鼠标按下记录独立于触摸计数。详见上级 README.md。
