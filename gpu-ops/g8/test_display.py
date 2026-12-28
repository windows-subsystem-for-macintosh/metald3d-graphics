# SPDX-License-Identifier: GPL-3.0-or-later
"""No system monitor or driver installation; the shipping panel is never a raw sink."""
from pathlib import Path
import sys, unittest, json
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
V=ROOT/'gpu-ops/g3/v26'
sys.path.insert(0,str(V))
import render
import display_study


class Recovery(unittest.TestCase):
    def test_production_unmodified(self):
        stable=(V/'panel_accel.py').read_bytes()
        self.assertNotIn(b'screen-span',stable)
        candidate=display_study.patch_panel(stable)
        self.assertIn(b'0<right-left<=8500000000',candidate)
        self.assertIn(b"self.force_after_sample=True",candidate)
        self.assertIn(b"if self.force_after_sample:",candidate)
        self.assertEqual((V/'panel_accel.py').read_bytes(),stable)
        compile(candidate,'panel_receiver.py','exec')
        with self.assertRaises(ValueError):
            display_study.patch_panel(stable.replace(b'out=C.c_void_p();rect=',b'out=None;rect='))

    def test_reject_runtime_failure(self):
        folder=ROOT/'wsm-logs/wsm-g3-v26-20261227-131419-703573'
        state=json.loads((folder/'status.json').read_bytes())
        self.assertEqual(state['renderer'],'lab')
        self.assertTrue(state['stopped'] and state['after_verified'])
        self.assertIn('0x887a0020',(folder/'render.log').read_text())
        with patch.dict(render.os.environ,WSM_RENDERER='lab'):
            with self.assertRaisesRegex(RuntimeError,'renderer fault'):
                render.summarize(folder,state)

    def test_no_false_rejection(self):
        folder=ROOT/'wsm-logs/wsm-g3-v26-20261227-130734-4381ba'
        state=json.loads((folder/'status.json').read_bytes())
        self.assertEqual(state['renderer'],'lab')
        self.assertTrue(state['stopped'] and state['after_verified'])
        with patch.dict(render.os.environ,WSM_RENDERER='lab'):
            render.summarize(folder,state)

if __name__=='__main__':
    unittest.main(verbosity=2)
