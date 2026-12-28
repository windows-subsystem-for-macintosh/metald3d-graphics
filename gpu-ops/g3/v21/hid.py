# SPDX-License-Identifier: GPL-3.0-or-later
"""Private, container-only interactive HID bridge for the isolated WSM test guest."""
import datetime, json, os, re, socket, struct, threading, time, urllib.request
from pathlib import Path
ROOT=Path('/tmp/wsm15panel')
SOCK=ROOT/'hid.sock'
keys=dict(zip('abcdefghijklmnopqrstuvwxyz',range(4,30)))
keys.update(zip('1234567890',range(30,40)))
keys.update(enter=40,esc=41,backspace=42,tab=43,space=44,minus=45,slash=56,right=79,left=80,down=81,up=82,ctrl=224,shift=225,alt=226,cmd=227)
def device(magic,product,flags,uid,name):
    return struct.pack('<4sIIII40s128s',magic,0,4660,product,flags,uid,name)
def packet(key,down):
    return struct.pack('<4sIIII',b'IDKK',0,7,keys[key],int(down))
def mouse(x,y,buttons=0):
    return struct.pack('<4sIIffffI',b'IDMR',0,buttons,x,y,0.,0.,0)
def point(x,y,buttons=0):
    if not (0<=x<1280 and 0<=y<800): raise ValueError()
    return struct.pack('<4sIIff',b'IDPT',buttons,1,x/1280,y/800)
def status():
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open('http://127.0.0.1:8080/api/status',timeout=3) as f:
        return json.load(f)
def serve():
    os.umask(0o077)
    assert Path('/.dockerenv').exists() and ROOT.is_dir() and not ROOT.is_symlink()
    server=socket.socket(socket.AF_UNIX)
    server.bind(str(SOCK))
    server.listen(1)
    state={'cursor':None,'cursor_count':0,'frame_seq':None,'alive':True}
    link=socket.create_connection(('127.0.0.1',27042),timeout=5)
    link.settimeout(None)
    link.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
    def read():
        try:
            with link.makefile('rb') as f:
                while True:
                    h=f.read(16)
                    if len(h)!=16:break
                    tag,a,b,c=struct.unpack('<4sIII',h)
                    size=0
                    if tag in (b'IDFB',b'IDCB'):
                        size=a*b*4
                        if size>8<<20:break
                        if tag==b'IDFB': state['frame_seq']=c
                        else:state['cursor_bitmap']=[a,b,c]
                    elif tag==b'IDCP':
                        state['cursor']=[*struct.unpack('<hh',h[4:8]),b&65535,b>>16,bool(c>>31)]
                        state['cursor_count']+=1
                    elif tag==b'IDKL':state['led']=b
                    elif tag==b'IDCX':size=36
                    if size and len(f.read(size))!=size:break
        finally: state['alive']=False
    threading.Thread(target=read,daemon=True).start()
    send=link.sendall
    send(struct.pack('<4sIIII',b'IDCU',1,0,0,0))
    send(device(b'IDKB',33,130825,b'c5c9ac00-f864-4cbe-98f2-bd9280fa0621',b'WSM-Keyboard'))
    send(device(b'IDMD',34,873,b'e79e5456-c731-4d1b-a590-281dfba09b7a',b'WSM-Mouse'))
    def chord(*parts):
        assert all(k in keys for k in parts)
        held=[]
        try:
            for k in parts:
                send(packet(k,1)); held.append(k); time.sleep(.085)
        finally:
            for k in reversed(held):
                send(packet(k,0)); time.sleep(.055)
    def action(req):
        op=req['op']; args=req.get('args',[])
        if op=='status':return
        if op=='signin':
            # Only the documented image fixture, supplied in memory by the workstation.
            assert (ROOT/'sent-once').exists()==False
            assert any(p.read_text().strip()=='SecurityAgent' for p in Path('/proc').glob('[0-9]*/comm') if p.is_file())
            assert not any(p.read_text().strip()=='Finder' for p in Path('/proc').glob('[0-9]*/comm') if p.is_file())
            value=req['fixture']
            assert re.fullmatch('[a-z]{6}',value)
            (ROOT/'sent-once').touch(exist_ok=False)
            for k in value: chord(k)
            time.sleep(.4); chord('enter')
        elif op=='probe':
            for k in 'wsm27':chord(k)
        elif op=='key':
            assert len(args)==1 and args[0] in ('esc','enter','cmd+n','cmd+w','cmd+f','cmd+a','cmd+shift+g','backspace','tab','right','left','down','up','cmd+1','cmd+2','cmd+3','cmd+4','cmd+shift+h')
            chord(*args[0].split('+'))
        elif op in ('move','click','rightclick'):
            x,y=map(int,args); send(point(x,y))
            if op!='move':
                time.sleep(.25)
                try:send(point(x,y,1 if op=='click' else 2)); time.sleep(.12)
                finally:send(point(x,y))
        elif op=='relative':
            x,y=map(int,args); assert max(abs(x),abs(y))<=500
            send(mouse(x,y))
        elif op in ('left','right'):
            try:send(mouse(0,0,1 if op=='left' else 2)); time.sleep(.11)
            finally:send(mouse(0,0,0))
        elif op=='finish':
            (ROOT/'finish').touch()
        else: raise ValueError()
    while True:
        conn,_=server.accept()
        with conn:
            conn.settimeout(10)
            response={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat()}
            try:
                req=json.loads(conn.makefile('rb').readline(2048))
                op=req['op']
                assert op in ('status','signin','probe','key','move','click','rightclick','relative','left','right','finish')
                response.update(op=op,before=dict(state),panel=status())
                if op not in ('finish','status'):
                    s=response['panel']
                    assert state['alive'] and s['connected'] and s['power'] and (s['width'],s['height'])==(1280,800)
                action(req)
                time.sleep(.4)
                response.update(sent=op not in ('status','finish'),ok=True)
            except Exception as exc:
                response.update(ok=False,error=type(exc).__name__)
            response['after']=dict(state)
            data=json.dumps(response)
            with (ROOT/'hid.jsonl').open('a') as f:print(data,file=f)
            try:conn.sendall(data.encode())
            except OSError:pass
            if (ROOT/'finish').exists():break
    link.close()
if __name__=='__main__': serve()
