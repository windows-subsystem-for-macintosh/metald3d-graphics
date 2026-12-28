#!/usr/bin/env python3
"""Verify restored application visibility without touching a credential, running guest or VM."""
import sys,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
T=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(T))
import autologin
LOG=T.parents[2]/'wsm-logs'
class Restore(unittest.TestCase):
    def test_foreground_apps(self):
        for rel in ('wsm-g3-v25-20261227-122806-325ac5/browser/diagnostic-ready.jpg','wsm-g3-v25-20261227-123130-143847/browser/screen-restored.jpg','wsm-g3-v25-20261227-052643-28cdea/panel/latest.jpg','wsm-g3-v25-20261227-045145-062704/browser/calc-ready-final.jpg','wsm-g3-v25-20261227-050333-ba35f7/browser/release-browser-check.jpg'):
            with self.subTest(rel=rel),Image.open(LOG/rel) as im:
                self.assertTrue(autologin.desktop_screen(im))
                self.assertFalse(autologin.login_screen(im))
    def test_landmark_quorum(self):
        fixture=LOG/'wsm-g3-v25-20261227-123130-143847/browser/screen-restored.jpg'
        stamp=autologin.stamp
        with Image.open(fixture) as im:
            for x in (21,338,402):
                with self.subTest(only=x):
                    with patch.object(autologin,'stamp',lambda pic,x0,*a: stamp(pic,x0,*a) if x0==x else 'missing'):
                        self.assertFalse(autologin.desktop_screen(im))
                    with patch.object(autologin,'stamp',lambda pic,x0,*a: stamp(pic,x0,*a) if x0!=x else 'missing'):
                        self.assertTrue(autologin.desktop_screen(im))
    def test_no_login_or_unknown(self):
        for path in [LOG/'wsm-g3-v21-20261227-003626-9541b9/checks'/name for name in ('login.jpg','post.jpg','empty.jpg')]:
            with Image.open(path) as im:
                self.assertFalse(autologin.desktop_screen(im))
        with Image.new('RGB',(1280,800),'black') as blank:
            self.assertFalse(autologin.desktop_screen(blank))
        with Image.new('L',(640,400),170) as unknown:
            self.assertFalse(autologin.desktop_screen(unknown))
    def test_login_still_excluded(self):
        with Image.open(LOG/'wsm-g3-v25-20261227-123130-143847/browser/screen-restored.jpg') as im,patch.object(autologin,'login_screen',return_value=True):
            self.assertFalse(autologin.desktop_screen(im))
if __name__=='__main__':unittest.main(verbosity=2)
