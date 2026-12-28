# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import os
os.chdir(Path(__file__).resolve().parent)
folder=Path('../g3/v23')
p=folder/'panel_accel.py'
t=Path('evidence/stage1/panel_accel.py').read_text().replace('import json,os,time','import json,os,time,threading')
i=t.index('class Engine:')
t=t[:i]+'''class Frame:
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

'''+t[i:]
t=t.replace("C.POINTER(Metrics)]","C.POINTER(Metrics),C.POINTER(C.c_uint),C.POINTER(C.c_void_p)]")
t=t.replace('        self.ptr=self.dll', '''        self.dll.wsm_full.argtypes=[C.c_char_p,C.c_void_p,C.c_ulong]
        self.dll.wsm_full.restype=C.c_int
        self.full_encodes=0
        self.ptr=self.dll''')
t=t.replace('        out=C.c_void_p()','        out=C.c_void_p();rect=(C.c_uint*4)();plane=C.c_void_p()')
t=t.replace('C.byref(self.stats))','C.byref(self.stats),rect,C.byref(plane))')
t=t.replace('        return C.string_at(out,n) if n else None',"""        if not n:return None
        x,y,w,h=rect
        if not w or not h or x+w>1280 or y+h>800 or any(v%16 for v in rect):
            raise RuntimeError('region out of range')
        return Frame(self,C.string_at(out,n),tuple(rect),plane)""")
t=t.replace('return dict(mode=self.mode,**','return dict(mode=self.mode,full_encodes=self.full_encodes,**')
i=t.index('    compile(t')
t=t[:i]+'''    change('                if not jpg:',"""                patch = None
                if jpg and hasattr(jpg,'full'):
                    if self.headers.get('X-WSM-Patch')=='1' and after==str(wsm_seq-1) and wsm_seq>1 and jpg.rect!=(0,0,1280,800):
                        patch=','.join(map(str,jpg.rect))
                        jpg=jpg.patch
                    else:
                        jpg=jpg.full()
                if not jpg:""")
    change('                self.send_header("X-WSM-Frame", str(wsm_seq))', """                self.send_header("X-WSM-Frame", str(wsm_seq))
                if patch:self.send_header("X-WSM-Rect",patch)""")
    change('                            last_seq = bridge.frames','                            last_seq = bridge.frames\\\\n                        if hasattr(jpg,"full"):jpg=jpg.full()')
'''+t[t.index('    compile(t',i):]
p.write_text(t)
v=folder/'viewer.py'
s=Path('evidence/stage1/viewer.py').read_text()
s=s.replace('img{display:block;','canvas{display:block;').replace('<img id="screen" draggable="false" tabindex="0" alt="Mac 桌面">','<canvas id="screen" width="1280" height="800" tabindex="0" aria-label="Mac 桌面"></canvas>')
s=s.replace("let enabled=false,held=0,running=false,queue=[],frameURL='',seen=0;","let enabled=false,held=0,running=false,queue=[],seen=0;")
i=s.index('async function watch()')
j=s.index('watch();',i)
s=s[:i]+"""const ctx=img.getContext('2d',{alpha:false});
let full=0,partial=0,streamBytes=0;
img.oncontextrestored=()=>{seen=0};
async function watch(){
 while(true){
  if(!enabled||document.hidden){await pause(150);continue}
  let bitmap;
  try{
   const response=await fetch('/frame.jpg',{headers:{'X-WSM-After':String(seen),'X-WSM-Patch':'1'},cache:'no-store',signal:AbortSignal.timeout(5500)});
   if(response.status===204)continue;
   if(!response.ok)throw Error('frame');
   const seq=Number(response.headers.get('X-WSM-Frame'));
   if(!Number.isSafeInteger(seq)||seq<1)throw Error('counter');
   const area=response.headers.get('X-WSM-Rect');
   const rect=area?area.split(',').map(Number):[0,0,1280,800];
   const [x,y,w,h]=rect;
   if(rect.length!==4||rect.some(n=>!Number.isInteger(n)||n<0)||x+w>1280||y+h>800||w<1||h<1)throw Error('bad bounds');
   if(area&&(!seen||seq!==seen+1))throw Error('missing base');
   const blob=await response.blob();bitmap=await createImageBitmap(blob);
   if(!enabled||bitmap.width!==w||bitmap.height!==h||(area&&seq!==seen+1))throw Error('out of sync');
   ctx.drawImage(bitmap,x,y);seen=seq;
   if(area)partial++;else full++;
   streamBytes+=blob.size;
   img.dataset.frame=seq;img.dataset.patches=partial;img.dataset.full=full;img.dataset.bytes=streamBytes;
   veil.hidden=true;img.dispatchEvent(new Event('wsmframe'));
  }catch(e){seen=0;await pause(250)}
  finally{if(bitmap)bitmap.close()}
 }
}
"""+s[j:]
s=s.replace(" $('state').textContent=s.connected?s.width+' × '+s.height+' · 帧 '+s.frames:'等待连接';",""" const gpu=s.scanout?.mode==='adreno'&&s.scanout.submits>0?'Adreno · D3D12 输出':'CPU 输出';
 $('state').textContent=s.connected?gpu+' · '+s.width+' × '+s.height+' · 帧 '+s.frames:'等待连接';""")
v.write_text(s)
