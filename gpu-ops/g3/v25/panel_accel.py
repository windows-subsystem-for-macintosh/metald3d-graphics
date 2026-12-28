# SPDX-License-Identifier: GPL-3.0-or-later
"""IDRW opt-in: one host-only receive/convert/encode worker per test panel."""
import ctypes as C
import json,os,time,threading,socket,struct,stat,array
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
        self.dll.wsm_receive.argtypes=[C.c_void_p,C.c_int,C.c_uint,C.c_int,C.POINTER(C.c_void_p),C.POINTER(Metrics),C.POINTER(C.c_uint),C.POINTER(C.c_void_p),C.c_int]
        self.dll.wsm_receive.restype=C.c_int
        self.dll.wsm_full.argtypes=[C.c_char_p,C.c_void_p,C.c_ulong]
        self.dll.wsm_full.restype=C.c_int
        self.full_encodes=0
        self.ring=os.environ.get('WSM_XFER')=='ring'
        self.fd=None
        self.shared=0
        self.acked=0
        self.reconnects=-1
        self.last_serial=0
        self.ptr=self.dll.wsm_init(b'/opt/wsm/panel.dxil',int(self.mode=='adreno'))
        if not self.ptr:raise RuntimeError('WSM scanout failed to start; no automatic downgrade')
        self.stats=Metrics()
        self.history=Path('/tmp/wsm15panel/scanout.jsonl')
        self.last=0
    def open(self,host,port):
        if self.fd is not None:os.close(self.fd);self.fd=None
        if self.ring:
            s=socket.socket(socket.AF_UNIX)
            s.connect('/tmp/wsm24.sock')
        else:
            s=socket.create_connection((host,port),timeout=5)
            s.settimeout(None)
            s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        self.last_serial=0
        self.reconnects+=1
        s.sendall(struct.pack('<4sIIII',b'IDRW',2 if self.ring else 1,0,0,0))
        return s
    def header(self,s,exact):
        import fcntl
        if not self.ring or self.fd is not None:
            return struct.unpack('<4I',exact(s,16))
        h,anc,flags,addr=s.recvmsg(16,socket.CMSG_SPACE(4),socket.MSG_CMSG_CLOEXEC)
        fds=[]
        for level,typ,data in anc:
            if (level,typ)==(socket.SOL_SOCKET,socket.SCM_RIGHTS):
                fds.extend(array.array('i',data))
        try:
            if not h:raise EOFError()
            if len(h)<16:h+=exact(s,16-len(h))
            if h[:4]!=b'IDMF':
                if fds:raise RuntimeError('unexpected handles')
                return struct.unpack('<4I',h)
            if flags&socket.MSG_CTRUNC or len(fds)!=1 or struct.unpack('<III',h[4:])!=(3,8192000,2):
                raise RuntimeError('invalid ring')
            f=fds[0];st=os.fstat(f)
            if not stat.S_ISREG(st.st_mode) or st.st_size!=3*8192000 or (fcntl.fcntl(f,fcntl.F_GET_SEALS)&0x17)!=0x17:
                raise RuntimeError('unsealed ring')
            self.fd=fds.pop()
            return struct.unpack('<4I',exact(s,16))
        finally:
            for f in fds:os.close(f)
    def receive(self,s,fmt,force,seq,via_ring):
        slot=-1
        if self.ring!=via_ring:raise RuntimeError('wrong transport')
        if self.ring:
            slot=seq&3
            if slot>=3 or seq>>2<=self.last_serial or self.fd is None:raise RuntimeError('invalid ticket')
            self.last_serial=seq>>2
        out=C.c_void_p();rect=(C.c_uint*4)();plane=C.c_void_p()
        n=self.dll.wsm_receive(self.ptr,self.fd if self.ring else s.fileno(),fmt,int(force),C.byref(out),C.byref(self.stats),rect,C.byref(plane),slot)
        if n<0:
            if n==-1:raise EOFError()
            raise RuntimeError('scanout failure '+str(n))
        if self.mode=='adreno' and (not self.stats.tick_freq or not self.stats.submits):
            raise RuntimeError('missing GPU counter')
        if self.ring:
            self.shared+=1
            # CPU snapshot and D3D12 commands have completed. Acknowledge only this generation.
            s.sendall(struct.pack('<4sIIII',b'IDAK',slot,seq,0,0));self.acked+=1
        now=time.monotonic()
        if self.history.parent.is_dir() and (now-self.last>=.5 or self.stats.calls<=5):
            self.last=now
            row=dict(utc=time.time(),seq=seq,pid=os.getpid(),**self.status())
            with self.history.open('a') as log:print(json.dumps(row),file=log)
        if not n:return None
        x,y,w,h=rect
        if not w or not h or x+w>1280 or y+h>800 or any(v%16 for v in rect):
            raise RuntimeError('region out of range')
        return Frame(self,C.string_at(out,n),tuple(rect),plane)
    def status(self):
        return dict(mode=self.mode,transport='ring' if self.ring else 'socket',shared=self.shared,acked=self.acked,reconnects=self.reconnects,full_encodes=self.full_encodes,**self.stats.values())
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
    begin=t.index("                s = socket.create_connection((self.host, self.port)")
    end=t.index("                with self.lock:",begin)
    t=t[:begin]+"""                s = self.engine.open(self.host,self.port)
                force=True
"""+t[end:]
    change('magic, a, b, c = struct.unpack("<4I", recv_exact(s, 16))','magic, a, b, c = self.engine.header(s,recv_exact)')
    begin=t.index('                    if magic == FRAME:')
    end=t.index('                        with self.cond:',begin)
    t=t[:begin]+'''                    if magic==FRAME:
                        if not (0<a<=4096 and 0<b<=4096):raise ValueError('invalid screen')
                        # A legacy frame can race IDRW on connect. Never publish it as hardware.
                        recv_exact(s,a*b*4)
                        continue
                    if magic in (0x48464449,0x424e4449,0x484d4449,0x424d4449):
                        if (a,b)!=(1280,800):raise RuntimeError('unsupported geometry')
                        jpg=self.engine.receive(s,int(magic in (0x48464449,0x484d4449)),force,c,magic in (0x484d4449,0x424d4449))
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
