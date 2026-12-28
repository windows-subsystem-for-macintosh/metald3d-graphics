#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic data only. Set CXX to run the portable trace helper smoke test."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from fs15 import analyze

HERE = Path(__file__).resolve().parent
STAMP = "2026-12-26T11:29:37.431374951Z "
ROW = ("fs15 pid=72 tid=600 seq=1 op=4 n=1 fd=8 cmd=8 req=3 aux=-1 err=9 host=9 acc=0 probe=0")


class TraceTest(unittest.TestCase):
    def parse(self, *lines):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, "test.log")
            p.write_text("".join(STAMP + line + "\n" for line in lines), encoding="utf-8")
            return analyze(p)

    def test_fs15_no_stacks(self):
        result = self.parse(ROW, ROW.replace("n=1 ", "n=2 ").replace("seq=1 ", "seq=3 "),
                            "fs15-cut pid=72 tid=600 op=4 failed=1 limit=192")
        self.assertEqual(result["source"], "fs15")
        self.assertEqual(result["trustd_dump_headers"], 0)
        self.assertEqual(result["limit_hits"], 1)
        self.assertEqual(result["groups"][0]["category"], "lock_mode_mismatch_at_probe")
        self.assertEqual(result["groups"][0]["count"], 2)

    def test_bad_descriptor_and_contention(self):
        result = self.parse(ROW.replace("acc=0 probe=0", "acc=-1 probe=9"),
                            ROW.replace("n=1 ", "n=2 ").replace("err=9 host=9", "err=35 host=11"))
        self.assertEqual([r["category"] for r in result["groups"]],
                         ["bad_fd_at_probe", "lock_contention_possible"])

    def test_query_is_not_write_request(self):
        result = self.parse(ROW.replace("cmd=8 ", "cmd=7 "))
        self.assertEqual(result["groups"][0]["category"], "other_ebadf")

    def test_strict_format_and_duplicate_slot(self):
        result = self.parse(ROW, ROW, ROW + " private-data", "xpc private-data", "fs15 invalid")
        self.assertEqual(result["events"], 2)
        self.assertEqual(result["malformed"], 2)
        self.assertEqual(result["duplicate_slots"], 1)
        self.assertNotIn("private-data", json.dumps(result))

    def test_legacy_by_dump_and_ipc(self):
        result = self.parse("[41] fcntl(0x8, 0x32, 0xabc123, 0) = errno 0x9",
                            "[41] > fcntl(0x8, 0x32, 0xabc123, 0)",
                            "[42] open(0xabc123, 0x202, 0, 0) = 0x8",
                            "[42] __semwait_signal(0x102, 0, 0x1, 0x1) = errno 0x3c",
                            "[55] fcntl(0x8, 0x32, 0xabc123, 0) = errno 0x9",
                            "ikernel: thread 41 (/sbin/trustd pid 99): in a call pc 0xabc123",
                            "ipc-send seq 11 tid 42 pid 99 proc trustd msg 456",
                            "ipc-send seq 17 tid 55 pid 75 proc tccd msg 456")
        self.assertEqual(result["source"], "v14_inferred")
        self.assertEqual(result["totals"], {"open": 1, "fcntl": 1, "sem_timeout": 1})
        self.assertEqual(result["groups"][0]["category"], "getpath_ebadf")
        self.assertNotIn("abc123", json.dumps(result))
        self.assertNotIn("11256099", json.dumps(result))

    def test_legacy_ambiguous_tid(self):
        result = self.parse("[41] fcntl(0x8, 0x32, 0xabc123, 0) = errno 0x9",
                            "ikernel: thread 41 (/sbin/trustd pid 99): running",
                            "ipc-send seq 2 tid 41 pid 100 proc tccd msg 0")
        self.assertEqual(result["events"], 0)
        self.assertEqual(result["ambiguous_tid_count"], 1)

    def test_no_fallback_when_malformed(self):
        result = self.parse("fs15 malformed", "[41] fcntl(0x8, 0x32, 0xabc123, 0) = errno 0x9",
                            "ikernel: thread 41 (/sbin/trustd pid 99): running")
        self.assertEqual(result["events"], 0)

    @unittest.skipUnless(os.environ.get("CXX"), "set CXX to run C++ helper smoke test")
    def test_compiled_logger(self):
        # Use exactly the helper from the patch. Stub only the external calls.
        patch = (HERE / "fs15.patch").read_text(encoding="utf-8")
        keep = patch[patch.index("+namespace fs15 {"):patch.index("+}  // namespace fs15")]
        source = CPP_STUB + "\n".join(s[1:] for s in keep.splitlines()) + "\n}\n" + CPP_TEST
        cxx = os.environ["CXX"]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, "test.cpp")
            p.write_text(source, encoding="utf-8")
            out = Path(d, "test.exe")
            if Path(cxx).name.lower() in ("cl", "cl.exe"):
                flags = ["/std:c++20", "/nologo", "/W4", "/WX", "/EHsc", f"/Fe:{out}"]
            else:
                flags = ["-std=c++20", "-Wall", "-Wextra", "-Werror", "-o", str(out)]
            subprocess.run([cxx, *flags, str(p)], cwd=d, check=True)
            subprocess.run([str(out)], cwd=d, check=True)


CPP_STUB = r"""
#include <atomic>
#include <cassert>
#include <cerrno>
#include <cstdio>
#include <cstdarg>
#include <cstring>
namespace stub {
struct Sys { int err, v0, v1; };
enum class Log { kIpc };
int lines = 0, queries = 0, mode = 0;
bool mask = false;
const char* proc_name = "trustd";
bool log_on(Log) { return mask; }
namespace ipc {
const char* ipc_proc_name() { return proc_name; }
unsigned ipc_trace_seq() { return 1; }
}
namespace proc { int self_pid() { return 3; } }
namespace fileport { constexpr int kPrivate = 2000; }
constexpr int kLogFd = 1000, F_GETFL = 3, O_PATH = 0x200000, O_ACCMODE = 3;
int gettid() { return 4; }
int fcntl(int fd, int command) {
  assert(fd == 6 && command == F_GETFL);
  ++queries;
  errno = 9;
  return mode;
}
char line[512];
void logf(const char* fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(line, sizeof line, fmt, ap);
  va_end(ap);
  ++lines;
  errno = 22;
}
"""
CPP_TEST = r"""
void test_logger() {
  const Sys fail{9, 5, 7};
  fs15::report(fail, fs15::Lock, 6);
  mask = true;
  proc_name = "trustd_helper";
  fs15::report(fail, fs15::Lock, 6);
  assert(!lines && !queries);
  proc_name = "trustd";
  errno = 17;
  auto r = fs15::report(fail, fs15::Lock, 6, 8, 3, -1, 9);
  assert(errno == 17 && r.err == 9 && r.v0 == 5 && r.v1 == 7);
  assert(strstr(line, "cmd=8 req=3 aux=-1 err=9 host=9 acc=0 probe=0"));
  mode = -1;
  fs15::report(fail, fs15::Lock, 6);
  assert(strstr(line, "acc=-1 probe=9"));
  mode = O_PATH;
  fs15::report(fail, fs15::Lock, 6);
  assert(strstr(line, "acc=4 probe=0"));
  for (int i = 0; i < 500; ++i) fs15::report(fail, fs15::Lock, 6);
  assert(lines == 193 && queries == 192 && strstr(line, "fs15-cut "));
  fs15::report({0, 0, 0}, fs15::Lock, 6);
  fs15::report(fail, fs15::Fcntl, -1);
  fs15::report(fail, fs15::Fcntl, 2000);
  fs15::report(fail, fs15::Fcntl, 1000);
  fs15::report(fail, fs15::Close, 6);
  assert(lines == 198 && queries == 193);
}
}
int main() { stub::test_logger(); }
"""
if __name__ == "__main__":
    unittest.main()
