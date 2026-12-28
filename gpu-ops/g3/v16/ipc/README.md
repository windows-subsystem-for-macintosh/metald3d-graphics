# WSM G3 v15 接收权与工作循环

将 `v15-ipc.patch` 叠加到已应用 `gpu-ops/g3/v11-ipc-trace.patch` 的 iDroid 独立构建副本，再编译 ikernel。补丁涉及 ipc.cpp、kevent.cpp、threads.cpp 和新增的 wsm_ready_trace.h。启用 `--log ipctrace` 即可，不需要 `trap`、`load` 或 `path`。

只对 trustd 输出以 `v15-ipc ` 开头的数字元数据，每进程至多 8192 条，超限再输出一条 limit。v11 的既有追踪仍是全局的，保留其中 tccd 的 `ipc-send` 行用于确定真实发送方和接收进程。每个日志只含一次启动。解析器接受 Docker UTC 时间前缀及无时间前缀的记录。

```sh
python3 ready_chain.py observations.log > ready.json
python3 -B -m unittest -v test_ready_chain
python3 -B check_patch.py --compiler clang++
```

运行检查时保留本目录在 WSM 下的相对位置。check_patch 使用临时副本验证补丁正反向应用，指定 Clang 时另编译运行真实的挂钩、就绪回调、激活和日志代码，平台依赖由测试替代。该项不覆盖 ARM64 全量构建。

## 如何判断

- 先看 `capture_warning`、采集器丢弃计数和采样时间窗。缺少事件、截断或发生代次冲突时不能从空列表推断死锁或从未注册。
- `trustd[].ports[]` 以 PID、任务、端口 ID 和代次区分。每个端口独立列出 tccd 发送、接收权转移及出队。发送端的 Mach 名不参与接收端关联。连接消息携带的接收权必须在同一接收线程的 `rseq` 上完成 copyout，才能列入 `hooks[].transfer_lines`。单独的 `desc` 仍可能回滚。
- `backlog_at_install` 表示在 IPC 锁内安装 hook 时已存在积压。`ready` 仅在 cookie、接收名、kqueue、workloop 与最终绑定一致时匹配。同步回调会早于 watch_key 赋值，允许绑定前的零值键。参看原始 knote 的 stage 数字，1 对应就绪回调，2 对应绑定完成，3 对应加入激活列表后，4 对应尝试收取。
- `active_with_servicer` 要求注册已完成、knote 启用且在激活列表上、未处于安装或收取操作，且工作循环已有服务线程。`servicer_tid` 来源于同一进程的线程注册或改名记录。此时无需再请求第二个服务线程。若与文件重试重叠，需对照相同 PID、TID 的采样判断，重叠本身不足以证明因果。
- `collect` 是尝试。`dequeues[].out.err=0` 表示消息已成功复制到接收方。`delivery` 表示对应 cookie 的工作循环事件列表完成复制，仍须核对事件的 `err`。两者不能互相替代，均无法单独证明业务已应答。单独的 `service` 不说明具体端口。端口集合、同端口多个客户端和队列上其他请求须分开复核。

