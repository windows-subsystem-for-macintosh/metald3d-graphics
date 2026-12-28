# WSM G3 v15 · trustd 文件操作诊断

v14 的记录 L234380 显示就绪事件落到 kq 21，服务线程端口为 0x4a03，按同轮线程注册 L132126 对应线程 600。两次采样 L281770、L316857 都进入 SQLite 睡眠。共享逐帧表第二次仅到 frame 4，只有第一次保留了外层 XPC、dispatch workloop 帧。未证明就绪端口 0x7c03 指向业务端口 2414/4，也未证明睡眠由锁失败引起。

优先确认同一线程反复失败的 fcntl 命令号。参考实现中，命令 50、102 在 fd_guest_path 无法构造来宾路径时也会返回 EBADF。命令 7–10、90–93 才交给 bsd_lock.cpp。等待超时 60 本身符合 __semwait_signal 的定时等待返回值。未修改文件访问权限、锁行为、定时或信任检查。

## 接入与运行

在独立的诊断源码树应用 v11-ipc-trace.patch 后，应用本目录的 fs15.patch。已应用 v11 的副本只做后两步。以下命令中的 G3 指向 gpu-ops/g3 的绝对路径。

```sh
git apply "$G3/v11-ipc-trace.patch"
git apply --check --whitespace=error "$G3/v15/fs/fs15.patch"
git apply "$G3/v15/fs/fs15.patch"
```

沿用诊断启动器的 `--log frames,ipctrace`。关闭 ipctrace 即关闭此次观测。新增记录仅在来宾进程名精确等于 trustd 时输出。采集端需保留 `fs15 `、`fs15-cut ` 两种行。不要开启 trap、path 等含字符串或正文的详细追踪。

```sh
python3 "$G3/v15/fs/fs15.py" "$ROUND/container.log"
CXX=c++ python3 "$G3/v15/fs/test_fs15.py" -v
```

每次只输入一轮日志。JSON 输出有事件时退出 0，读取失败退出 1，无可用事件退出 2。v15 可独立于栈转储解析。旧版 v14 仅在无新版记录时按当前日志内可唯一关联到 trustd 的线程推断，结果标为 v14_inferred。该模式依赖已有线程、IPC 和系统调用记录，无法排除未记录的线程复用，也没有主机锁错误或探测结果。

## 判读

| 值 | 含义 |
|---|---|
| pid、tid、seq | 来宾 PID、宿主 TID、进程内 v11 序号。按轮次和进程关联。 |
| op 0 / 1 / 2 | do_open 返回、close_guest_slot 返回、duplicated 返回。open 的 req 为请求访问模式，aux 为是否请求创建。dup 的 fd 是源，aux 是目标或失败返回值。 |
| op 3 / 4 / 5 | 普通 fcntl、fcntl 记录锁、信号量等待超时。cmd 为 Darwin 命令。锁 req 的 1、2、3 分别表示读、解锁、写，0 表示无效种类。 |
| err / host | 来宾 errno / 最后一次宿主记录锁调用的 errno。0 成功，-1 表示无对应值。 |
| acc / probe | 调用后一次 F_GETFL 快照。acc 0 只读、1 只写、2 读写、4 O_PATH。probe 为该探测的宿主 errno，-1 表示跳过，0 成功。快照可能与并发关闭、复用交错。 |
| first / last | 同一组事件在输入日志中第一次、最后一次出现的行号。first_seq / last_seq 仅 v15 提供。 |
| n / limit_hits | 每个操作的成功和失败各最多保留 192 条。首次超限输出一次 fs15-cut。上限后不再执行探测。 |
| malformed / duplicate_slots / groups_omitted | 格式错误、重复计数槽、摘要省略的分组数。摘要只展示前 64 组，优先错误和重复事件。 |

当 host=9 且 probe=9，先查相同 fd 的关闭、替换和重用。当 host=9 且锁为写、acc=0，核查先前 open 是否降为只读。若命令为 50/102 且 probe=0，先查路径映射。出现 host=11/13 才进一步核对锁竞争与访问条件。上述现象均需联系同轮 workloop、后续出队和 32006 应答验证因果。

仅在原有锁结构复制后取得请求种类，不新增来宾内存读取。未输出路径、文件内容、锁范围、授权值或原始参数地址。未覆盖 BSD 分发前拒绝、所有私有描述符、openbyid、文件描述符跨进程转移与各类内部关闭。测试覆盖真实日志辅助函数的模拟调用与合成日志解析，整机和 ARM64 构建另行验证。
