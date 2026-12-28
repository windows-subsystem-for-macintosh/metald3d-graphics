# SPDX-License-Identifier: GPL-3.0-or-later
"""Native endpoint, lease and login isolation using fake data and the actual staged panel."""
from pathlib import Path
import unittest,sys,time,types,json,os,struct,tempfile,io,http.client,threading
from unittest.mock import patch,Mock
from PIL import Image
import native_panel
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'g3/v26'))
sys.modules['baseline']=types.SimpleNamespace(require=lambda b,s: None if b else (_ for _ in ()).throw(ValueError(s)))
import runner,launch_wsl
P=types.ModuleType('panel_accel')
raw=native_panel.patch_panel((HERE.parent/'g3/v26/panel_accel.py').read_bytes())
exec(compile(raw,'diagnostic','exec'),vars(P))


class Panel(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ,WSM_SCANOUT='adreno'),patch.dict(sys.modules,panel_accel=P):
            src=runner.panel_with_seq((launch_wsl.REF/'docker/web-panel.py').read_bytes())
            self.n={'__name__':'test'}
            exec(compile(src,'web-panel.py','exec'),self.n)
        bridge=self.n['PanelBridge']('localhost',0)
        self.n['phase']=lambda:'desktop'
        self.engine=types.SimpleNamespace(ring=True,native_until=0,native_jpeg=0)
        bridge.engine=self.engine
        bridge.connected=True;bridge.power=True;bridge.frames=9
        self.data=b'\x17\x3f\xc0\xff'*(1280*800)
        bridge.jpeg=P.NativeFrame(self.engine,self.data,333)
        self.bridge=bridge
        self.server=self.n['ThreadingHTTPServer'](('127.0.0.1',0),self.n['make_handler'](bridge))
        threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':.02},daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def get(self,path='/desktop.bgra',after=0,origin=None,special='1'):
        port=self.server.server_port
        c=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
        try:
            c.request('GET',path,headers={'Origin':origin or 'http://127.0.0.1:'+str(port),
                       'Content-Type':'application/json','X-WSM-Native':special,'X-WSM-After':str(after)})
            r=c.getresponse()
            return r.status,r.getheader('X-WSM-Frame'),r.read()
        finally:c.close()

    def test_full_frame(self):
        code,n,data=self.get()
        self.assertEqual((code,n),(200,'9'))
        self.assertEqual(data,self.data)
        self.assertEqual(self.engine.native_jpeg,0)
        self.assertGreater(self.engine.native_until,time.monotonic())
        self.assertLessEqual(self.engine.native_until-time.monotonic(),3.5)

    def test_blocked(self):
        self.assertEqual(self.get(origin='http://example.invalid')[0],403)
        self.assertEqual(self.get(special='0')[0],403)
        for state in ('waiting','submitted','manual'):
            self.n['phase']=lambda:state
            self.assertEqual(self.get()[0],403)
        self.assertEqual(self.engine.native_until,0)

    def test_pause(self):
        self.bridge.power=False
        self.assertEqual(self.get()[0],204)
        self.bridge.power=True
        self.assertEqual(self.get(after=9)[0],204)

    def test_fallback(self):
        code,n,data=self.get('/frame.jpg')
        self.assertEqual((code,n),(200,'9'))
        with Image.open(io.BytesIO(data)) as im:
            self.assertEqual(im.size,(1280,800))
            self.assertLessEqual(max(abs(a-b) for a,b in zip(im.getpixel((100,100)),(192,63,23))),3)
        self.assertEqual(self.get('/frame.jpg')[2],data)
        self.assertEqual(self.engine.native_jpeg,1)

    def test_receiver(self):
        e=object.__new__(P.Engine)
        e.ring=True;e.last_serial=0;e.fd=15;e.native_count=e.native_acked=0
        e.native_until=time.monotonic()+3.5;e.native_latest=None;e.native_force=False
        sock=Mock()
        with patch.object(P.os,'pread',create=True,return_value=self.data) as read:
            frame=e.receive(sock,0,False,6,True)
            self.assertEqual(frame.bgra,self.data)
            read.assert_called_with(15,4096000,16384000)
            sock.sendall.assert_called_with(struct.pack('<4sIIII',b'IDAK',2,6,0,0))
            with self.assertRaises(RuntimeError):e.receive(sock,0,False,6,True)
            self.assertIsNone(e.receive(sock,0,False,8,True))
            self.assertEqual(e.native_count,e.native_acked)
            self.assertEqual(e.native_count,2)
            self.assertTrue(e.native_force)
        with patch.object(P.os,'pread',create=True,return_value=b'short'):
            with self.assertRaises(RuntimeError):e.receive(sock,0,False,13,True)
        self.assertEqual(e.native_acked,2)

    def test_stock_is_unchanged(self):
        src=(HERE.parent/'g3/v26/panel_accel.py').read_bytes()
        self.assertNotIn(b'desktop.bgra',src)
        with self.assertRaises(ValueError):
            native_panel.patch_panel(src.replace(b'self.shared+=1',b'self.shared += 1'))


if __name__=='__main__':unittest.main(verbosity=2)
