# SPDX-License-Identifier: GPL-3.0-or-later
"""WSM 25 release admission, UI and evidence. Local only, no Docker or remote machine."""
import contextlib
import hashlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import render
import stage
import viewer
import live_stats


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Temporary(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.test = Path(d.name).resolve()


class Packages(Temporary):
    def setUp(self):
        super().setUp()
        self.bank = self.test / 'build/wsm'
        self.pkg = self.bank / 'pkg-b'
        self.out = self.test / 'output'
        self.pkg.mkdir(parents=True)
        (self.bank / 'CURRENT').write_text('pkg-b\n')
        src = self.test / 'tools/live_worker.py'
        src.parent.mkdir()
        src.write_text('pass\n')
        self.files = {'r1/libmetald3d.so': b'fixture', 'lvp-md.so': b'adapter',
                      'r1/policy.txt': b'4 0 96 resident memo\n'}
        for n in ('1','2'):
            for suffix in ('.dxil','.bind'):
                self.files['r1/shaders/' + n * 64 + suffix] = (n+suffix).encode()
        self.manifest = self.pkg / 'manifest.json'
        self.data = dict(abi='WSM25', count=2, pairs=1, sha256={})
        for key,data in self.files.items():
            f = self.pkg / key
            f.parent.mkdir(exist_ok=True, parents=True)
            f.write_bytes(data)
            self.data['sha256'][key] = sha(data)
        self.manifest.write_text(json.dumps(self.data))

    def launch(self, mode='adaptive', **env):
        with patch.dict(os.environ, env, clear=True), contextlib.redirect_stdout(io.StringIO()):
            stage.stage(self.test, self.out, mode)

    def test_adaptive(self):
        self.launch()
        self.assertFalse((self.out / 'md/ab-control').exists())
        self.assertEqual((self.out / 'md/r1/mode.txt').read_text(),'adaptive 4 0 96 resident memo\n')
        self.assertTrue((self.out / 'worker/tools/live_worker.py').is_file())

    def test_shadow(self):
        self.launch('verify')
        self.assertEqual((self.out / 'md/r1/mode.txt').read_text(),'verify 2 16384 1\n')
        self.assertFalse((self.out / 'worker').exists())

    def test_marker(self):
        self.launch(WSM_AB='1', WSM_DEMO='1')
        self.assertEqual((self.out / 'md/ab-control').read_text().strip(),sha(self.manifest.read_bytes()))

    def test_no_implicit_control(self):
        with self.assertRaises(ValueError):
            self.launch(WSM_AB='1')
        self.assertFalse((self.out / 'md/ab-control').exists())

    def test_corrupt(self):
        (self.pkg / 'r1/libmetald3d.so').write_bytes(b'broken')
        with self.assertRaisesRegex(ValueError,'digest mismatch'):
            self.launch()

    def test_link(self):
        f = self.pkg / 'lvp-md.so'
        (self.test / 'other').write_bytes(f.read_bytes())
        f.unlink()
        f.symlink_to(self.test / 'other')
        with self.assertRaisesRegex(ValueError,'Invalid member'):
            self.launch()

    def test_no_pair(self):
        self.data['pairs'] = 0
        self.manifest.write_text(json.dumps(self.data))
        with self.assertRaisesRegex(ValueError,'No qualified'):
            self.launch('hardware')

    def test_mismatched_binding(self):
        h = self.data['sha256']
        h['r1/shaders/'+64*'3'+'.bind'] = h.pop('r1/shaders/'+64*'1'+'.bind')
        self.manifest.write_text(json.dumps(self.data))
        with self.assertRaisesRegex(ValueError,'Unmatched shader'):
            self.launch()

    def test_invalid_preset(self):
        with self.assertRaises(ValueError):
            self.launch(WSM_PRESET='../other')
        (self.bank / 'CURRENT').write_text('../skip')
        with self.assertRaises(ValueError):
            self.launch()

    def test_invalid_mode(self):
        with self.assertRaises(ValueError):
            self.launch('fake')

    def compact(self):
        self.pkg.rename(self.bank / 'pkg-d')
        path = self.test / 'src/metald3d/wsm/compile.py'
        path.parent.mkdir(parents=True)
        path.write_text('# original\n')
        variant = self.bank / 'compact-compiler.py'
        variant.write_text('# proof-capable\n')
        return path, variant

    def test_compact_stages_its_own_compiler(self):
        src, alt = self.compact()
        with patch.object(stage, 'COMPACT_COMPILER', sha(alt.read_bytes())):
            self.launch(WSM_PRESET='compact')
        self.assertEqual((self.out/'worker/src/metald3d/wsm/compile.py').read_bytes(),alt.read_bytes())
        self.assertEqual(src.read_text(),'# original\n')

    def test_wrong_compiler(self):
        self.compact()
        with self.assertRaisesRegex(ValueError, 'Unexpected compact'):
            self.launch(WSM_PRESET='compact')


class Counters(Temporary):
    def setUp(self):
        super().setUp()
        self.root = self.test / 'panel'
        self.root.mkdir()
        self.path = self.root / 'metal-state.json'
        self.revision = self.test / 'revision'
        self.revision.write_text('1\n')
        ns = {'json': json}
        exec(viewer.SUPPORT.replace('/opt/wsm/md/revision', str(self.revision)), ns)
        ns['_WS_ROOT'] = self.root
        self.check = ns['metal_status']
        self.snap = dict(mode='adaptive', revision=1, opportunities=18, taken=4, memo=3,
                         software=11, checks=4, learned=1, dynamic=4, submits=6, ticks=239,
                         frequency=19200000, errors=0)
        self.log = self.test / 'render.log'
        self.log.write_text('md3d adapter=Adreno hardware=1 timestamp_hz=19200000\n')

    def model(self, **kwargs):
        s = dict(self.snap, **kwargs)
        self.path.write_text(json.dumps(s))
        return s

    def test_retirement(self):
        self.model()
        self.assertEqual(self.check(),self.snap)
        self.model(memo=4)
        self.assertIsNone(self.check())
        self.model(memo=True,opportunities=16)
        self.assertIsNone(self.check())
        self.model(ticks=0)
        self.assertIsNone(self.check())

    def test_core(self):
        self.snap.pop('memo')
        self.model(opportunities=15)
        self.assertEqual(self.check()['memo'],0)

    def test_gate(self):
        self.model()
        self.revision.write_text('0\n')
        self.assertIsNone(self.check())
        self.revision.write_text('1\n')
        self.assertEqual(self.check(), self.snap)

    def test_intervals(self):
        a=dict(self.snap, frames=32)
        b=dict(a, frames=34, opportunities=26, taken=7, dynamic=5, software=14, memo=5,
               submits=8, ticks=19439)
        result=live_stats.interval(a,b)
        self.assertEqual(result['gpu_ms'],1)
        self.assertEqual(result['taken'],3)
        self.assertEqual(result['dynamic'],1)
        self.assertEqual(result['memo'],2)
        self.assertEqual(result['frames'],2)
        self.assertIsNone(live_stats.interval(b,a))
        self.assertIsNone(live_stats.interval(None,a))
        self.assertIsNone(live_stats.interval(a,dict(b,revision=2)))

    def test_read_only(self):
        sample=dict(connected=True,power=True,metal=self.snap,frames=32)
        self.assertEqual(live_stats.snapshot(sample),dict(self.snap,frames=32))
        self.assertIsNone(live_stats.snapshot(dict(sample,metal=None)))
        for bad in (dict(dynamic=5),dict(errors=2),dict(ticks=False),dict(memo=0),dict(mode='verify')):
            with self.assertRaises(ValueError):
                live_stats.snapshot(dict(sample,metal=dict(self.snap,**bad)))

    def test_incomplete(self):
        self.path.write_text('{')
        self.assertIsNone(self.check())
        self.model(mode='audit')
        self.assertIsNone(self.check())

    def test_no_software_claim(self):
        with patch.dict(os.environ, WSM_RENDERER='adaptive'):
            self.model()
            render.summarize(self.test,{'renderer':'adaptive','compiler_exit':0})
            for bad in (dict(taken=0,software=15),dict(errors=1),dict(memo=2),dict(submits=0)):
                self.model(**bad)
                with self.assertRaises(RuntimeError):
                    render.summarize(self.test,{'renderer':'adaptive'})
            self.model()
            with self.assertRaises(RuntimeError):
                render.summarize(self.test,{'renderer':'adaptive','compiler_exit':1})

    def test_no_shadow_write(self):
        with patch.dict(os.environ, WSM_RENDERER='verify'):
            self.model(mode='verify')
            with self.assertRaises(RuntimeError):
                render.summarize(self.test,{'renderer':'verify'})
            self.model(mode='verify',taken=0,software=18,learned=0,memo=0,dynamic=0)
            render.summarize(self.test,{'renderer':'verify'})


if __name__=='__main__':
    unittest.main()
