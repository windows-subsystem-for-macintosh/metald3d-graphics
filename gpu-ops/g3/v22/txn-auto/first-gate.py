# SPDX-License-Identifier: GPL-3.0-or-later
"""One normal HID login in the provisioned, isolated 1280x800 lab guest. No system login files."""
import hashlib,json,os,socket,struct,time
from pathlib import Path
from PIL import Image

# Reference samples from v18, v20 and v21 (no saved screen data in the executable).
def stamp(gray,x0,y0,x1,y1,level):
    bits=bytes(gray.getpixel((x,y))>level for y in range(y0,y1,3) for x in range(x0,x1,3))
    return hashlib.sha256(bits).hexdigest()[:16]

def login_screen(im):
    if im.size!=(1280,800):return False
    y=im.convert('L')
    return (stamp(y,580,586,700,630,210)=='147afa8e64e8ae56' and  # test account
            stamp(y,518,660,718,700,170)=='d62cf44cc9831e81' and  # empty prompt, not dots
            stamp(y,812,650,872,708,148)=='aa8f138cb1f350be' and
            stamp(y,456,718,824,786,175)=='a73b9ac1248a0907')

def desktop_screen(im):
    if im.size!=(1280,800):return False
    y=im.convert('L')
    return (stamp(y,100,5,197,48,120)=='b6b36c17f38217ab' or
            stamp(y,129,700,186,755,110)=='a2ce49ce49f55e94')

def hid_login(value):
    if len(value)!=6 or not all(97<=x<=122 for x in value):
        raise ValueError('not the documented lab fixture')
    with socket.create_connection(('127.0.0.1',27042),timeout=3) as link:
        link.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        for ch in [*(b-97+4 for b in value),40]:
            if ch==40:time.sleep(.35)
            for pressed in (1,0):
                link.sendall(struct.pack('<4sIIII',b'IDKY',7,ch,pressed,0))
                time.sleep(.085 if pressed else .065)
        time.sleep(.2)

def live_services():
    names=set()
    for d in Path('/proc').glob('[0-9]*'):
        try:
            name=(d/'comm').read_text().strip()
            if name in {'Finder','Dock','WindowServer','SecurityAgent','loginwindow','SystemUIServer'} and (
                    d/'exe').samefile('/usr/local/bin/ikernel'):
                names.add(name)
        except OSError:pass
    return names

class Gate:
    def __init__(self,folder,value,services=live_services,send=hid_login):
        self.folder,self.services,self.send=folder,services,send
        self.value=value
        self.matches=[]
        self.record={'mode':'fixture' if value else 'manual','attempts':0,'history':[]}
        self.transition('waiting' if value else 'manual',0,0)
    def transition(self,phase,ms,seq):
        self.phase=phase
        self.record['phase']=phase
        self.record['history'].append(dict(phase=phase,elapsed_ms=ms,seq=seq))
        tmp=self.folder/'gate.tmp'
        tmp.write_text(json.dumps(self.record,indent=2))
        tmp.replace(self.folder/'gate.json')
    def observe(self,ev):
        if self.phase=='desktop':return
        t=ev['elapsed_ms']
        seq=ev.get('frame',0)
        if self.phase=='waiting' and (t>480000 or ev.get('panel',{}).get('wsm_down',[0])[0]):
            self.value=None
            self.transition('manual',t,seq)
        if self.phase=='submitted' and t-self.record['history'][-1]['elapsed_ms']>480000:
            self.transition('manual',t,seq)
        if not seq or ev['result']=='blank_or_low_contrast':return
        jpg=self.folder/'latest.jpg'
        if hashlib.sha256(jpg.read_bytes()).hexdigest()!=ev['sha256']:return
        with Image.open(jpg) as im:
            if desktop_screen(im) and {'Finder','Dock','WindowServer'}<=self.services():
                self.value=None
                (self.folder/'desktop.jpg').write_bytes(jpg.read_bytes())
                self.record['desktop_sha256']=ev['sha256']
                self.transition('desktop',t,seq)
                return
            if self.phase!='waiting':return
            if not login_screen(im):
                self.matches.clear()
                return
        names=self.services()
        if not {'SecurityAgent','WindowServer','loginwindow'}<=names or names & {'Dock','Finder'}:
            self.matches.clear()
            return
        if self.matches and (seq<=self.matches[-1][1] or t-self.matches[-1][0]>4500):
            self.matches.clear()
        self.matches.append((t,seq))
        if len(self.matches)<3 or t-self.matches[0][0]<1000:return
        # No retry on a partial send or a failed login; no replay after lock.
        token,self.value=self.value,None
        self.record['attempts']=1
        self.transition('submitted',t,seq)
        try:self.send(token)
        except Exception:
            self.transition('manual',t,seq)
