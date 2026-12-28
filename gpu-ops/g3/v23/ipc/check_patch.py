#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Apply both patches in an isolated directory and exercise the real hook path with stubs."""
import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from ready_chain import analyze

HERE = Path(__file__).resolve().parent
REF = HERE.parents[3] / "ref" / "idroid-head"
V11 = HERE.parents[1] / "v11-ipc-trace.patch"
V15 = HERE / "v15-ipc.patch"


def extract(text, start):
    pos = text.index(start)
    return text[pos:text.index("\n}", pos) + 2]


def exercise(kernel, compiler, flags):
    ipc = (kernel / "ipc.cpp").read_text()
    kev = (kernel / "kevent.cpp").read_text()
    trace = (kernel / "wsm_ready_trace.h").read_text()
    trace = "\n".join(line for line in trace.splitlines() if not line.startswith(("#pragma", "#include")))
    # Compile the patch's unchanged C++ bodies against small, local stand-ins for
    # platform operations. This is not an arm64 build or a test of the OS scheduler.
    code = r"""
#include <atomic>
#include <cassert>
#include <cerrno>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#define gettid() (host_tid)
int host_tid = 777;
namespace idroid {
enum class Log { kTrap, kIpc };
bool enabled = false;
const char* program = "other";
bool log_on(Log l) { return enabled && l == Log::kIpc; }
void logf(const char* s, ...) __attribute__((format(printf, 1, 2)));
void logf(const char* s, ...) {
  va_list args; va_start(args, s); std::vprintf(s, args); va_end(args);
  std::puts(""); errno = EBUSY;
}
namespace proc { int self_pid() { return 19; } }
namespace ipc {
int current_task() { return 23; }
const char* ipc_proc_name() { return program; }
}
}
""" + trace + r"""
namespace idroid::ipc {
using ReadyHook = void (*)(uint64_t);
enum class Kind { kSet, kNormal };
struct Entry { uint32_t port=3; bool recv=true, pset=false; };
struct Port {
  Kind kind=Kind::kNormal;
  int hook_task=-1;
  uint32_t hook_name=0, count=2, gen=4;
  uint64_t hook_cookie=0;
  bool hook_posted=false;
  const void *ready_head=nullptr, *head=this;
};
struct Table { Port ports[4]; } table;
Table* g=&table;
int g_task=current_task();
std::atomic<ReadyHook> g_hook{nullptr};
struct IpcHold { IpcHold(){} ~IpcHold(){} };
constexpr uint32_t kDead=~0u;
Entry* entry(uint32_t name) { static Entry e; return name==4099 ? &e : nullptr; }
uint64_t port_key(uint32_t p) { return (uint64_t{g->ports[p].gen} << 32) | p; }
void start_watch() {}
""" + extract(ipc, "uint64_t set_ready_hook(") + r"""
}
namespace idroid::kevent {
constexpr int kMaxKnotes=2, EVFILT_MACHPORT=-8;
struct Kev { int filter=EVFILT_MACHPORT; uint64_t ident=4099; int flags=0, qos=0; };
struct Knote {
  Kev kev;
  uint64_t hook_cookie=(1ull<<32)|1, watch_key=0;
  bool active=false, used=true, dying=false, enabled=true, busy=true, in_active=false;
  int kq=1;
  uint32_t activations=0;
} g_knotes[kMaxKnotes];
struct Kq {
  uint64_t wl_id=617;
  uint32_t servicer=123, owner=0;
  bool requested=false, servicing=true, workq=false;
  int wl_qos=0;
} g_kqs[2];
int requests=0;
void arm_wl_watchdog() {}
void signal_kq(int) {}
void active_list_add(int i) { g_knotes[i].in_active=true; }
bool is_manager(int) { return false; }
namespace threads {
void workloop_request(uint64_t,int) { ++requests; }
void kevent_request(bool) {}
}
""" + extract(kev, "enum class MachStage") + "\n" + extract(kev, "void activate(int i) {") + "\n" + extract(
        kev, "void port_ready_locked(uint64_t cookie) {") + r"""
}
int main() {
  using namespace idroid;
  using namespace kevent;
  program="trustd";
  WSM_READY("thread", "thread=%u", 1u);
  program="other"; enabled=true;
  WSM_READY("thread", "thread=%u", 2u);
  program="trustd"; errno=EDOM;
  WSM_READY("thread", "thread=%u", 123u);
  host_tid=444;
  std::puts("ipc-send seq 3 tid 20 pid 81 proc tccd msg 19 size 80 -> name 0x803 id 3 gen 4 right 17 recv-task 23 recv-pid 19 q 2 nsets 0");
  auto& k = g_knotes[1];
  assert(!ipc::set_ready_hook(0,port_ready_locked,k.hook_cookie));
  k.watch_key=ipc::set_ready_hook(4099, port_ready_locked, k.hook_cookie);
  assert(k.watch_key==(uint64_t{4}<<32|3));
  assert(k.active && k.in_active && k.activations==1 && requests==0);
  k.busy=false;
  trace_mach(MachStage::Bind, k);
  if (k.active) activate(1);
  assert(requests==0 && !g_kqs[1].requested);
  port_ready_locked(k.hook_cookie+(1ull<<32));
  assert(k.activations==2);
  g_kqs[1].servicing=false;
  g_kqs[1].servicer=0;
  activate(1);
  assert(requests==1 && g_kqs[1].requested);
  for(int i=0;i<8220;i++) WSM_READY("thread", "thread=%u", 23u);
  assert(errno==EDOM);
}
"""
    source = kernel / "probe.cpp"
    source.write_text(code)
    exe = kernel / "probe.exe"
    subprocess.run([compiler, *flags, "-std=c++20", "-Werror", "-Wall", "-Wextra",
                    str(source), "-o", str(exe)], check=True)
    lines = subprocess.check_output([str(exe)], text=True).splitlines()
    report = analyze(lines)
    assert not report["malformed_lines"] and len(lines) == 8194
    group = report["trustd"][0]
    assert group["limit"] and not group["ticket_gaps"]
    assert lines[0].endswith("thread=123") and lines[-1].startswith("v15-ipc limit ")
    hook = group["ports"][0]["hooks"][0]
    assert hook["ready"][0]["id"] == 0 and hook["backlog_at_install"]
    assert hook["active_with_servicer"][0]["servicer_tid"] == 777
    assert not hook["collect"] and not hook["delivery"]
    print("PASS: host C++20 hook callback, cookie, servicer, request, log gate, errno and cap")


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--compiler", help="Path to clang++ for the optional host probe")
    args.add_argument("--include", help="Optional host C++ header directory")
    opts = args.parse_args()
    with TemporaryDirectory(dir=HERE) as tmp:
        kernel = Path(tmp) / "kernel"
        kernel.mkdir()
        for file in ("ipc.cpp", "ipc.h", "iokit.cpp", "log.h", "main.cpp", "threads.cpp", "kevent.cpp"):
            shutil.copyfile(REF / "kernel" / file, kernel / file)
        for patch in (V11, V15):
            subprocess.run(["git", "apply", "--check", "--whitespace=error-all", str(patch)],
                           cwd=tmp, check=True)
            subprocess.run(["git", "apply", str(patch)], cwd=tmp, check=True)
        subprocess.run(["git", "apply", "--check", "--reverse", str(V15)], cwd=tmp, check=True)
        print("PASS: v11 + v15 apply and v15 reverse check")
        if opts.compiler:
            exercise(kernel, opts.compiler, ["-isystem", opts.include] if opts.include else [])


if __name__ == "__main__":
    main()
