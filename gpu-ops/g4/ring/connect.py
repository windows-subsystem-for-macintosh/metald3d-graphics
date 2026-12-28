# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
root=Path(__file__).resolve().parents[3]
d=root/'gpu-ops/g3/v24'
def orig(name):return (d.parent/'v23'/name).read_text(encoding='utf8').replace('v23-','v24-').replace('WSM23','WSM24').replace('v23 session','v24 session')
for name in ('start_desktop.py','desktopctl.py','test_sustain.cjs','test_viewer.cjs','test_auto.cjs'):
 (d/name).write_text(orig(name))
s=orig('launch_wsl.py').replace("HERE.parents[1]/'g4'/name","HERE.parents[1]/'g4/ring'/name")
s=s.replace("        settings['LP_NUM_THREADS']=threads","""        settings['LP_NUM_THREADS']=threads
        settings['WSM_XFER']=os.environ.get('WSM_XFER','ring')
        if settings['WSM_XFER'] not in ('ring','socket'):raise ValueError('invalid transport')""")
s=s.replace("get('WSM_HZ','30')","get('WSM_HZ','24')").replace("get('WSM_LP_THREADS','8')","get('WSM_LP_THREADS','6')")
(d/'launch_wsl.py').write_text(s)
s=orig('runner.py')
s=s.replace("    env = [",'''    if os.environ['WSM_XFER']=='ring' and os.environ['WSM_SCANOUT']!='legacy':
        flags += ' --panel-socket /tmp/wsm24.sock'
    env = ["WSM_XFER="+os.environ['WSM_XFER'],''')
s=s.replace("    return 0 if state['desktop']",'''        if os.environ['WSM_XFER']=='ring':
            check(final['shared']==final['calls'] and final['shared']>0,'frame transport mismatch')
    return 0 if state['desktop']''')
(d/'runner.py').write_text(s)
s=orig('panel_accel.py').replace('import json,os,time,threading','import json,os,time,threading,socket,struct,fcntl,stat,array')
s=s.replace('C.POINTER(C.c_uint),C.POINTER(C.c_void_p)]','C.POINTER(C.c_uint),C.POINTER(C.c_void_p),C.c_int]')
s=s.replace('        self.full_encodes=0','''        self.full_encodes=0
        self.ring=os.environ.get('WSM_XFER')=='ring'
        self.fd=None
        self.shared=0
        self.acked=0
        self.reconnects=-1
        self.last_serial=0''')
s=s.replace('    def receive(self,s,fmt,force,seq):','''    def open(self,host,port):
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
            self.last_serial=seq>>2''')
s=s.replace('self.ptr,s.fileno(),fmt','self.ptr,self.fd if self.ring else s.fileno(),fmt')
s=s.replace('rect,C.byref(plane))','rect,C.byref(plane),slot)')
s=s.replace('        now=time.monotonic()',"""        if self.ring:
            self.shared+=1
            # CPU snapshot and D3D12 commands have completed. Acknowledge only this generation.
            s.sendall(struct.pack('<4sIIII',b'IDAK',slot,seq,0,0));self.acked+=1
        now=time.monotonic()""")
s=s.replace('seq=seq,mode=self.mode,pid=os.getpid(),**self.stats.values()','seq=seq,pid=os.getpid(),**self.status()')
s=s.replace('return dict(mode=self.mode,full_encodes=',"""return dict(mode=self.mode,transport='ring' if self.ring else 'socket',shared=self.shared,acked=self.acked,reconnects=self.reconnects,full_encodes=""")
i=s.index("    change('                s.settimeout(None)'")
j=s.index("    begin=t.index",i)
s=s[:i]+'''    begin=t.index("                s = socket.create_connection((self.host, self.port)")
    end=t.index("                with self.lock:",begin)
    t=t[:begin]+"""                s = self.engine.open(self.host,self.port)
                force=True
"""+t[end:]
    change('magic, a, b, c = struct.unpack("<4I", recv_exact(s, 16))','magic, a, b, c = self.engine.header(s,recv_exact)')
'''+s[j:]
s=s.replace('if magic in (0x48464449,0x424e4449):','if magic in (0x48464449,0x424e4449,0x484d4449,0x424d4449):')
s=s.replace('int(magic==0x48464449),force,c)','int(magic in (0x48464449,0x484d4449)),force,c,magic in (0x484d4449,0x424d4449))')
(d/'panel_accel.py').write_text(s)
