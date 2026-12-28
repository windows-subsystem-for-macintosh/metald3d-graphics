# SPDX-License-Identifier: GPL-3.0-or-later
import os, sys, unittest, http.client, types, tempfile, threading, struct, hashlib, json, time
from pathlib import Path
import autologin as al
from PIL import Image
from unittest.mock import Mock,patch
import launch_wsl as launch
sys.modules['baseline']=types.SimpleNamespace(require=lambda ok,msg:None if ok else (_ for _ in ()).throw(ValueError(msg)))
import runner
here=Path(__file__).resolve().parent
checks=launch.ROOT/'wsm-logs/wsm-g3-v21-20261227-003626-9541b9/checks'
class TestGate(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder=Path(d.name)
        self.serv={'loginwindow','WindowServer','SecurityAgent'}
        self.sent=[]
        self.gate=al.Gate(self.folder,b'abcdef',lambda:self.serv,self.sent.append)
    def feed(self,name,n=1,duration=None):
        b=(checks/(name+'.jpg')).read_bytes()
        (self.folder/'latest.jpg').write_bytes(b)
        self.gate.observe(dict(frame=n,elapsed_ms=duration or 550*n,result='candidate',sha256=hashlib.sha256(b).hexdigest()))
    def test_match(self):
        self.feed('login',1);self.feed('post',2)
        self.assertFalse(self.sent)
        self.feed('empty',3)
        self.assertEqual(self.sent,[b'abcdef'])
        self.feed('empty',4)
        self.assertEqual(len(self.sent),1)
        self.assertNotIn('abcdef',(self.folder/'gate.json').read_text())
        self.serv={'Dock','Finder','WindowServer'};self.feed('file-menu',5)
        self.assertEqual(self.gate.phase,'desktop')
        self.assertEqual((self.folder/'desktop.jpg').read_bytes(),(checks/'file-menu.jpg').read_bytes())
    def test_both_backgrounds(self):
        for name in (checks/'empty.jpg',launch.ROOT/'wsm-logs/wsm-g3-v22-20261227-005239-3e3adf/live-recognition.jpg'):
            with Image.open(name) as im:self.assertTrue(al.login_screen(im))
        with Image.open(checks/'builtin.jpg') as im:self.assertFalse(al.login_screen(im))
    def test_unexpected(self):
        for p in ('builtin','after-login','authenticating','finder-window','keyboard','goto','workspace','file-menu'):
            for n in range(1,5): self.feed(p,n)
        self.assertFalse(self.sent)
    def test_process_gate(self):
        self.serv={'loginwindow','WindowServer'}
        for i in range(1,5):self.feed('empty',i)
        self.assertFalse(self.sent)
    def test_stale(self):
        for i in range(1,6):self.feed('empty',1,i*600)
        self.assertFalse(self.sent)
    def test_manual(self):
        self.gate=al.Gate(self.folder,b'',lambda:self.serv,self.sent.append)
        for i in range(1,6):self.feed('empty',i)
        self.assertFalse(self.sent)
    def test_timeout(self):
        for i in range(1,6):self.feed('empty',i,490000+i*800)
        self.assertFalse(self.sent)
        self.assertEqual(self.gate.phase,'manual')
    def test_failure_no_repeat(self):
        self.gate.send=Mock(side_effect=TimeoutError())
        for i in range(1,8): self.feed('empty',i)
        self.gate.send.assert_called_once()
        self.assertEqual(self.gate.phase,'manual')
    def test_packet(self):
        with patch.object(al.socket,'create_connection') as conn,patch.object(al.time,'sleep'):
            al.hid_login(b'abcdef')
            a=[struct.unpack('<4sIIII',x.args[0]) for x in conn.return_value.__enter__.return_value.sendall.call_args_list]
        self.assertEqual(a,[(b'IDKY',7,k,down,0) for k in [4,5,6,7,8,9,40] for down in (1,0)])
class Panel(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder=Path(d.name)
        source=runner.panel_with_seq((launch.REF/'docker/web-panel.py').read_bytes())
        ns={'__name__':'mock'}
        exec(compile(source,'web-panel.py','exec'),ns)
        ns['_WS_ROOT']=self.folder
        self.bridge=ns['PanelBridge']('localhost',1)
        self.bridge.send_raw=Mock(return_value=True)
        self.server=ns['ThreadingHTTPServer'](('127.0.0.1',0),ns['make_handler'](self.bridge))
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.gate=al.Gate(self.folder,b'')
    def request(self,data,origin=None):
        client=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=3)
        headers={'Content-Type':'application/json','Origin':origin or 'http://127.0.0.1:'+str(self.server.server_port)}
        client.request('POST','/api/hid',json.dumps(data),headers)
        r=client.getresponse();r.read();client.close()
        return r.status
    def read_frame(self,after):
        conn=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=4)
        conn.request('GET','/frame.jpg',headers={'X-WSM-After':str(after)})
        res=conn.getresponse()
        data=(res.status,res.getheader('X-WSM-Frame'),res.read())
        conn.close()
        return data
    def test_first_then_static(self):
        self.bridge.frames=17
        self.bridge.jpeg=(checks/'file-menu.jpg').read_bytes()
        self.assertEqual(self.read_frame(0),(200,'17',self.bridge.jpeg))
        self.assertEqual(self.read_frame(17),(204,None,b''))
    def test_wake_on_next_frame(self):
        self.bridge.frames=22
        self.bridge.jpeg=(checks/'file-menu.jpg').read_bytes()
        def replace():
            with self.bridge.cond:
                self.bridge.frames=23
                self.bridge.jpeg=(checks/'context.jpg').read_bytes()
                self.bridge.cond.notify_all()
        t=threading.Timer(.17,replace)
        t.start()
        self.assertEqual(self.read_frame(22),(200,'23',(checks/'context.jpg').read_bytes()))
        t.join()
    def test_hid(self):
        self.assertEqual(self.request(dict(kind='chord',key=10,mods=10)),204)
        packet=self.bridge.send_raw.call_args.args[0]
        self.assertEqual([x[2:] for x in struct.iter_unpack('<4sIIII',packet)],[(k,1,0) for k in [225,227,10]]+[(k,0,0) for k in [10,227,225]])
        self.assertEqual(self.request(dict(kind='press',mask=1,x=.5,y=.5)),204)
        self.assertEqual(struct.unpack('<4sIIff',self.bridge.send_raw.call_args.args[0]),(b'IDPT',1,1,.5,.5))
        self.assertEqual(self.request(dict(kind='release',mask=0,x=.5,y=.5)),204)
    def test_reject(self):
        data=dict(kind='chord',key=17,mods=8)
        self.assertEqual(self.request(data,'https://not-local.invalid'),403)
        self.assertEqual(self.request(dict(kind='chord',key=102,mods=0)),400)
        self.assertEqual(self.request(dict(kind='motion',x=8,y=0,mask=0)),400)
        self.gate.transition('waiting',1,0)
        self.assertEqual(self.request(data),403)
        self.bridge.send_raw.assert_not_called()
if __name__=='__main__':unittest.main(verbosity=2)
