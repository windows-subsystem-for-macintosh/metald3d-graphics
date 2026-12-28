# SPDX-License-Identifier: GPL-3.0-or-later
"""IDRW opt-in: one host-only receive/convert/encode worker per test panel."""
import ctypes as C
import json,os,time,threading
from pathlib import Path
class Metrics(C.Structure):
    _fields_=[(k,C.c_uint64) for k in 'calls published dirty bytes submits tick_freq fmt8 fmt16 errors'.split()]+[(k,C.c_double) for k in 'recv_ms dispatch_ms gpu_ms encode_ms'.split()]
    def values(self):
        return {k:getattr(self,k) for k,t in self._fields_}
class Frame:
    """Owned, immutable image snapshot. Lazy full frame only for a new or lagging viewer."""
    def __init__(self,engine,jpg,rect,plane):
        self.engine,self.patch,self.rect=engine,jpg,rect
        self.lock=threading.Lock()
        if rect==(0,0,1280,800):
            self.complete=jpg
            self.planes=None
        else:
            self.complete=None
            self.planes=C.string_at(plane,1280*800*3//2)
    def full(self):
        with self.lock:
            if self.complete is None:
                dest=C.create_string_buffer(1280*800*4+65536)
                n=self.engine.dll.wsm_full(self.planes,dest,len(dest))
                if n<=0 or n>len(dest):raise ValueError('frame encode')
                self.complete=dest[:n]
                self.planes=None
                self.engine.full_encodes+=1
            return self.complete

class Engine:
    def __init__(self):
        self.mode=os.environ['WSM_SCANOUT']
        if self.mode not in ('adreno','cpu'):raise RuntimeError('explicit scanout required')
        self.dll=C.CDLL('/opt/wsm/libwsm_panel.so')
        self.dll.wsm_init.argtypes=[C.c_char_p,C.c_int]
        self.dll.wsm_init.restype=C.c_void_p
        self.dll.wsm_receive.argtypes=[C.c_void_p,C.c_int,C.c_uint,C.c_int,C.POINTER(C.c_void_p),C.POINTER(Metrics),C.POINTER(C.c_uint),C.POINTER(C.c_void_p)]
        self.dll.wsm_receive.restype=C.c_int
        self.dll.wsm_full.argtypes=[C.c_char_p,C.c_void_p,C.c_ulong]
        self.dll.wsm_full.restype=C.c_int
        self.full_encodes=0
        self.ptr=self.dll.wsm_init(b'/opt/wsm/panel.dxil',int(self.mode=='adreno'))
        if not self.ptr:raise RuntimeError('WSM scanout failed to start; no automatic downgrade')
        self.stats=Metrics()
        self.history=Path('/tmp/wsm15panel/scanout.jsonl')
        self.last=0
    def receive(self,s,fmt,force,seq):
        out=C.c_void_p();rect=(C.c_uint*4)();plane=C.c_void_p()
        n=self.dll.wsm_receive(self.ptr,s.fileno(),fmt,int(force),C.byref(out),C.byref(self.stats),rect,C.byref(plane))
        if n<0:
            if n==-1:raise EOFError()
            raise RuntimeError('scanout failure '+str(n))
        if self.mode=='adreno' and (not self.stats.tick_freq or not self.stats.submits):
            raise RuntimeError('missing GPU counter')
        now=time.monotonic()
        if self.history.parent.is_dir() and (now-self.last>=.5 or self.stats.calls<=5):
            self.last=now
            row=dict(utc=time.time(),seq=seq,mode=self.mode,pid=os.getpid(),**self.stats.values())
            with self.history.open('a') as log:print(json.dumps(row),file=log)
        if not n:return None
        x,y,w,h=rect
        if not w or not h or x+w>1280 or y+h>800 or any(v%16 for v in rect):
            raise RuntimeError('region out of range')
        return Frame(self,C.string_at(out,n),tuple(rect),plane)
    def status(self):
        return dict(mode=self.mode,full_encodes=self.full_encodes,**self.stats.values())
def install(data):
    t=data.decode('utf-8')
    def change(a,b):
        nonlocal t
        if t.count(a)!=1:raise ValueError('panel structure mismatch: '+a[:40])
        t=t.replace(a,b)
    change('        self.jpeg: bytes | None = None','''        self.jpeg: bytes | None = None
        self.engine = None''')
    change('        t = threading.Thread(target=self._loop, daemon=True)','''        import sys
        sys.path.insert(0,'/opt/wsm')
        from panel_accel import Engine
        self.engine = Engine()
        t = threading.Thread(target=self._loop, daemon=True)''')
    change('                s.settimeout(None)','''                s.settimeout(None)
                s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
                s.sendall(struct.pack('<4sIIII',b'IDRW',1,0,0,0))
                force=True''')
    begin=t.index('                    if magic == FRAME:')
    end=t.index('                        with self.cond:',begin)
    t=t[:begin]+'''                    if magic==FRAME:
                        if not (0<a<=4096 and 0<b<=4096):raise ValueError('invalid screen')
                        # A legacy frame can race IDRW on connect. Never publish it as hardware.
                        recv_exact(s,a*b*4)
                        continue
                    if magic in (0x48464449,0x424e4449):
                        if (a,b)!=(1280,800):raise RuntimeError('unsupported geometry')
                        jpg=self.engine.receive(s,int(magic==0x48464449),force,c)
                        force=False
                        if not jpg:continue
'''+t[end:]
    change('            except Exception:\n                with self.lock:', '''            except Exception as exc:
                if isinstance(exc,RuntimeError):
                    print('WSM panel hardware worker failed',flush=True)
                    raise
                with self.lock:''')
    change('class Handler(BaseHTTPRequestHandler):','''class Handler(BaseHTTPRequestHandler):
        disable_nagle_algorithm=True''')
    change('"frames": bridge.frames,','"frames": bridge.frames, "scanout": bridge.engine.status() if bridge.engine else None,')
    change('                if not jpg:'+chr(10),"""                patch = None
                if jpg and hasattr(jpg,'full'):
                    if self.headers.get('X-WSM-Patch')=='1' and after==str(wsm_seq-1) and wsm_seq>1 and jpg.rect!=(0,0,1280,800):
                        patch=','.join(map(str,jpg.rect))
                        jpg=jpg.patch
                    else:
                        jpg=jpg.full()
                if not jpg:
""")
    change('                self.send_header("X-WSM-Frame", str(wsm_seq))', """                self.send_header("X-WSM-Frame", str(wsm_seq))
                if patch:self.send_header("X-WSM-Rect",patch)""")
    change('                            last_seq = bridge.frames','                            last_seq = bridge.frames\n                        if hasattr(jpg,"full"):jpg=jpg.full()')
    compile(t,'web-panel.py','exec')
    return t.encode('utf8')
