#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""No connection, real firmware or guest credentials required."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import launch
import diagnosis

spec = importlib.util.spec_from_file_location("baseline", launch.HERE.parent/"g3-v14.py")
old = sys.modules['baseline'] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
import runner
sys.path.insert(0, str(launch.HERE/'ipc'))
from test_ready_chain import boot as ipc_fixture


class Integration(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(dir=launch.HERE)
        self.addCleanup(t.cleanup)
        self.dst = Path(t.name)

    def test_numeric_join_and_content_filter(self):
        ev = ipc_fixture()
        ev[5] = ev[5].split("Z ", 1)[1].replace("size 64", "size 4096")
        fs = "fs15 pid=71 tid=555 seq=9 op=4 n=1 fd=5 cmd=8 req=3 aux=-1 err=9 host=9 acc=0 probe=0"
        raw = ["strings: private", "  rcv id 1 size 4: deadbeef", "io_connect_method private",
               "fs15 private", "v15-ipc private", "login15 begin pid=57 tid=34 n=1",
               "ikernel: thread 555 (/private/sbin/trustd pid 71): in a call pc 0xabc lr 0x123 x16 334 x0 0 x1 0 x2 0",
               fs, *ev, fs.replace("n=1", "n=2").replace("seq=9", "seq=10"),
               "login15 end pid=57 tid=34 n=1 kr=0",
               "ipc-iokit-call seq 8 tid 41 pid 55 proc WindowServer kind 11 mig 2865 sel 4 class IOMobileFramebufferShim type 1 node 3 event-port 0 gpu-client 0",
               "frame info: swap 99 given with timestamps (us from now): private"]
        c = diagnosis.Collector()
        path = self.dst/'observations.log'
        c.pump(io.BytesIO(('\n'.join(raw)+'\n').encode()), path)
        self.assertIsNone(c.failed)
        self.assertNotIn("private", path.read_text())
        self.assertNotIn("deadbeef", path.read_text())
        self.assertTrue(c.early.is_set())
        result = diagnosis.summarize(self.dst)
        self.assertEqual(result['successful_32006'], 1)
        self.assertEqual(result['selectors']['IOMobileFramebufferShim/4'], 1)
        self.assertEqual(result['dumped_threads']['trustd'], 1)
        self.assertEqual(result['swaps']['given with timestamps'], 1)
        link = result['observed_active'][0]
        self.assertEqual((link['port'],link['gen'],link['tid']), (901,7,555))
        self.assertEqual(link['overlapping_errors'][0]['category'], "lock_mode_mismatch_at_probe")

    def test_failure_not_success(self):
        (self.dst/'observations.log').write_text(
            'login15 begin pid=15 tid=1 n=1\nlogin15 end pid=15 tid=1 n=1 kr=99\n'
            'login15 begin pid=15 tid=1 n=2\nlogin15 end pid=16 tid=1 n=2 kr=0\n'
            'login15 begin pid=15 tid=1 n=3\nlogin15 begin pid=15 tid=1 n=3\nlogin15 end pid=15 tid=1 n=3 kr=0\n')
        result = diagnosis.summarize(self.dst)
        self.assertEqual(result['successful_32006'], 0)
        self.assertTrue(result['ipc_capture_warning'])

    def test_http_seq_is_atomic(self):
        web = (launch.REF/'docker/web-panel.py').read_bytes()
        namespace = {"__name__": "panel_test"}
        exec(runner.panel_with_seq(web), namespace)
        bridge = namespace["PanelBridge"]("127.0.0.1", 27042)
        bridge.jpeg = b"frame-17"
        bridge.frames = 17
        with patch.object(bridge, "_send_touch", side_effect=[False, True, True]):
            self.assertFalse(bridge.touch(0, 0.2, 0.3))
            self.assertFalse(hasattr(bridge, "wsm_down"))
            self.assertTrue(bridge.touch(0, 0.2, 0.3))
            self.assertTrue(bridge.touch(2, 0.2, 0.3))
            self.assertEqual(bridge.wsm_down, (1, 17))
        class Lock:
            def __enter__(self):
                pass
            def __exit__(self, *args):
                bridge.frames = 18
                bridge.jpeg = b'frame-18'
        bridge.lock = Lock()
        class Wire:
            data = b''
            def makefile(self, *args):
                return io.BytesIO(b"GET /frame.jpg HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")
            def sendall(self, data):
                self.data += data
        wire = Wire()
        namespace["make_handler"](bridge)(wire, ("127.0.0.1", 8080), None)
        self.assertIn(b"X-WSM-Frame: 17\r\n", wire.data)
        self.assertEqual(wire.data.split(b"\r\n\r\n")[1], b"frame-17")
        self.assertEqual(bridge.frames, 18)
        with self.assertRaises((RuntimeError, ValueError)):
            runner.panel_with_seq(web.replace(b'with bridge.lock:', b'with other.lock:'))

    def test_stage_and_fetch(self):
        payload = launch.bundle()
        name = 'wsm-g3-v15-20261226-120000-abc001'
        home = self.dst/'huawei'
        (home/'wsm/logs').mkdir(parents=True)
        def run_mock(cmd, cwd):
            manifest = json.loads((cwd/'inputs.json').read_bytes())
            self.assertTrue(all(runner.sha256(cwd/rel) == digest for rel,digest in manifest['files'].items()))
            self.assertIn('login15 begin', (cwd/'src/kernel/trap.cpp').read_text())
            self.assertTrue((cwd/'src/kernel/wsm_ready_trace.h').is_file())
            self.assertIn('fs15-cut', (cwd/'src/kernel/bsd.cpp').read_text())
            self.assertIn('kIpc', (cwd/'src/kernel/log.h').read_text())
            self.assertEqual(cmd[2:], ['runner.py', 'audit'])
            (cwd/'status.json').write_text('{"exit":0}')
            (cwd/'raw.log').write_text('must stay local')
            return subprocess.CompletedProcess(cmd, 0)
        result = io.StringIO()
        with patch.object(Path, 'home', return_value=home), patch.object(subprocess, 'run', side_effect=run_mock), \
             contextlib.redirect_stdout(result), self.assertRaises(SystemExit) as exc:
            exec(launch.program(name, 'audit', payload), {})
        self.assertEqual(exc.exception.code,0)
        self.assertNotIn("raw.log",result.getvalue())
        out = self.dst/'retrieved'
        for line in result.getvalue().splitlines():
            launch.receive(line.encode(), out)
        self.assertEqual((out/'status.json').read_bytes(), b'{"exit":0}')
        with self.assertRaises(ValueError):
            launch.program('../invalid', 'fetch', b'')
        with self.assertRaises(ValueError):
            launch.receive(b'WSM15-FILE status.json bad Zm9v', out)
        with self.assertRaises(ValueError):
            launch.receive(b'WSM15-FILE ../status.json bad Zm9v', out)

    def test_boot_stops_owned_container_on_sampler_failure(self):
        calls = []
        class Stream:
            stdout = io.BytesIO()
            def wait(self, timeout):
                return 1
        def docker(*args):
            calls.append(args)
            if args[0]=='create':
                return 'cid-one'
            if args[0]=='inspect':
                return 'true' if sum(c[0]=='inspect' for c in calls)==1 else 'false'
        (self.dst/'frames').mkdir()
        (self.dst/'build').mkdir()
        for rel in ['frames/panel_capture.py','web-panel.py','build/ikernel','inputs.json']:
            (self.dst/rel).touch()
        state = {}
        with patch.object(old,'docker',side_effect=docker), patch.object(old,'check_idle'), \
             patch.object(old,'helper',return_value={'isolated':True}), patch.object(old,'preflight',return_value='verified'), \
             patch.object(runner,'idle'), patch.object(runner,'archive'), patch.object(subprocess,'Popen',return_value=Stream()), \
             patch.object(subprocess,'run') as stop, patch.object(runner,'monitor',side_effect=RuntimeError("sampler")), \
             self.assertRaisesRegex(RuntimeError,'sampler'):
            runner.boot(self.dst, 'verified', [], state)
        self.assertEqual(stop.call_args.args[0],['docker','stop','-t','15','cid-one'])
        self.assertTrue(state['stopped'] and state['after_verified'])
        create = next(c for c in calls if c[0]=='create')
        self.assertIn('none',create)
        self.assertFalse(any('trap,' in a or old.SOURCE + ',' in a for a in create))


if __name__ == "__main__":
    unittest.main()
