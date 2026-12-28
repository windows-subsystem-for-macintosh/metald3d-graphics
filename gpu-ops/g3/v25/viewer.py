# SPDX-License-Identifier: GPL-3.0-or-later
"""Convert the original touch-only test page into a loopback macOS HID viewer."""
HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>WSM · Finder</title>
<link rel="icon" href="data:,"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>
*{box-sizing:border-box}body{margin:0;background:#101318;color:#f4f6f8;font:14px system-ui,sans-serif;display:grid;place-content:center;min-height:100dvh}
main{width:min(98vw,calc((100dvh - 95px) * 1.6),1280px)}
header,footer{display:flex;gap:12px;justify-content:space-between;align-items:center;color:#b8c3d0;min-height:42px}
b{color:#f0f7ff;letter-spacing:.08em}button{border:1px solid #425567;background:#1e2934;color:#e9f2fa;border-radius:6px;padding:5px 10px;cursor:pointer}
section{position:relative;aspect-ratio:8/5;overflow:hidden;border-radius:5px;background:#080b0f}
canvas{display:block;width:100%;height:100%;object-fit:contain;touch-action:none;user-select:none;cursor:default}
section:focus-within{outline:2px solid #58c8a6}#veil{position:absolute;inset:0;background:#151e28;display:grid;place-content:center;text-align:center;line-height:2.5}
#veil[hidden]{display:none}small{color:#8ddac6}span{font-variant-numeric:tabular-nums}
main:fullscreen{display:grid;place-items:center;background:#080b0f}
main:fullscreen header,main:fullscreen footer{display:none}
main:fullscreen section{width:min(100vw,160dvh);border-radius:0;outline:none}
#state{font-variant-numeric:tabular-nums;text-align:center;font-size:13px}#state[data-live="1"]{color:#9cebd3}
@media(max-width:590px){#state{font-size:10px;letter-spacing:-.01em}header{gap:5px}header b{display:none}#hint{display:none}footer{justify-content:center}header{font-size:11px}}
</style></head>
<body><main><header><b>WSM / macOS</b><span id="state">正在连接…</span><button id="full">全屏</button></header>
<section><canvas id="screen" width="1280" height="800" tabindex="0" aria-label="Mac 桌面"></canvas><div id="veil"><b>WSM</b><span id="phase">等待测试来宾启动</span></div></section>
<footer><small id="hint">点击画面后使用鼠标和键盘 · Ctrl 映射为 ⌘</small>
<div><button data-chord="8,17">新建窗口</button> <button data-chord="10,10">前往文件夹</button> <button data-chord="0,41">Esc</button></div></footer></main>
<script>
const $=id=>document.getElementById(id), img=$('screen'), veil=$('veil');
let enabled=false,held=0,running=false,queue=[],seen=0;
let pos={x:.5,y:.5};
const codes={Enter:40,Escape:41,Backspace:42,Tab:43,Space:44,Minus:45,Equal:46,BracketLeft:47,BracketRight:48,Backslash:49,Semicolon:51,Quote:52,Backquote:53,Comma:54,Period:55,Slash:56,Home:74,PageUp:75,Delete:76,End:77,PageDown:78,ArrowRight:79,ArrowLeft:80,ArrowDown:81,ArrowUp:82};
for(let i=0;i<26;i++)codes['Key'+String.fromCharCode(65+i)]=4+i;
for(let i=0;i<10;i++)codes['Digit'+((i+1)%10)]=30+i;
async function flush(){
 if(running)return; running=true;
 try{while(queue.length){const cmd=queue.shift(); const r=await fetch('/api/hid',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(cmd)});
 if(!r.ok)throw Error('input');}}
 catch(e){queue=[];$('hint').textContent='输入未送达，请检查连接后再操作';}
 finally{running=false;}
}
function post(body){
 if(!enabled)return;
 const last=queue[queue.length-1];
 if(body.kind==='motion' && last && last.kind==='motion' && body.mask===last.mask)queue[queue.length-1]=body;
 else if(queue.length<96||body.kind==='release')queue.push(body);
 else $('hint').textContent='输入队列繁忙，请稍候';
 flush();
}
function pointer(e,kind,mask){
 const rect=img.getBoundingClientRect(), clamp=n=>Math.max(0,Math.min(.99999,n));
 pos={x:clamp((e.clientX-rect.left)/rect.width),y:clamp((e.clientY-rect.top)/rect.height)};
 held=mask;post({kind,mask,...pos});
}
document.addEventListener('fullscreenchange',()=>{if(enabled)img.focus()});
function release(){if(held){held=0;post({kind:'release',mask:0,...pos});}}
img.onpointerdown=e=>{if(!enabled||!e.isPrimary)return;e.preventDefault();img.focus();img.setPointerCapture(e.pointerId);pointer(e,'press',e.buttons&7)};
img.onpointermove=e=>{if(e.isPrimary)pointer(e,'motion',held)};
img.onpointerup=e=>{if(e.isPrimary)pointer(e,'release',0)};
img.onpointercancel=img.onlostpointercapture=window.onblur=release;
img.oncontextmenu=e=>e.preventDefault();
img.onwheel=e=>{e.preventDefault();post({kind:'wheel',dy:Math.max(-.4,Math.min(.4,e.deltaY/800)),dx:Math.max(-.4,Math.min(.4,e.deltaX/800))})};
img.onkeydown=e=>{if(!enabled||e.isComposing)return;const key=codes[e.code];if(!key)return;e.preventDefault();
 post({kind:'chord',key,mods:(e.shiftKey?2:0)|(e.altKey?4:0)|((e.metaKey||e.ctrlKey)?8:0)})};
for(const el of document.querySelectorAll('[data-chord]'))el.onclick=()=>{const [mods,key]=el.dataset.chord.split(',').map(Number);img.focus();post({kind:'chord',key,mods})};
$('full').onclick=()=>document.fullscreenElement?document.exitFullscreen():document.querySelector('main').requestFullscreen();
// Always decode a complete first frame. MJPEG in a static Finder session
// can wait forever for the NEXT boundary before painting the current frame.
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const ctx=img.getContext('2d',{alpha:false});
let full=0,partial=0,streamBytes=0,lastStats=performance.now(),sampleFrames=0;
function fps(){
 const now=performance.now(),n=full+partial,delta=now-lastStats;
 const value=delta>0?(n-sampleFrames)*1000/delta:0;
 lastStats=now;sampleFrames=n;
 return value<.1?'静止':value.toFixed(1)+' FPS';
}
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
   // The backend includes 16 pixels of unchanged MCU padding at internal
   // edges. Keep 8 for interpolation but never paste the decoder's edge.
   const l=x?8:0,t=y?8:0,cw=w-l-(x+w<1280?8:0),ch=h-t-(y+h<800?8:0);
   if(cw<1||ch<1)throw Error('bad guard band');
   ctx.drawImage(bitmap,l,t,cw,ch,x+l,y+t,cw,ch);seen=seq;
   if(area)partial++;else full++;
   streamBytes+=blob.size;
   img.dataset.frame=seq;img.dataset.patches=partial;img.dataset.full=full;img.dataset.bytes=streamBytes;
   veil.hidden=true;img.dispatchEvent(new Event('wsmframe'));
  }catch(e){seen=0;await pause(250)}
  finally{if(bitmap)bitmap.close()}
 }
}
watch();
async function poll(){
 try{
 const s=await (await fetch('/api/status',{cache:'no-store'})).json();
 enabled=s.connected&&s.power&&s.frames>0&&['desktop','manual'].includes(s.aqua);
 const m=s.metal, out=s.scanout?.mode==='adreno'&&s.scanout.submits>0;
 const active=m&&m.taken>0&&m.errors===0, state=$('state');
 const gpu=active?'MetalD3D · Adreno · 已绘制 '+m.taken.toLocaleString('en-US')+' 次':m?.errors?'MetalD3D 异常':m?.mode==='verify'?'参考比对 · 软件上屏':out?'Adreno · D3D12 输出':'软件绘制';
 state.dataset.live=active?'1':'0';
 state.title=m?'D3D12 绘制 '+m.taken+' / 软件绘制 '+m.software+' / 复用 '+(m.memo||0)+' / 通过动态验证 '+m.learned+' 组 / GPU 提交 '+m.submits+' / '+(out?'GPU 输出':'CPU 输出'):'';
 state.textContent=s.connected?gpu+' · '+s.width+' × '+s.height+' · '+fps()+' · #'+s.frames:'等待连接';
 if(!enabled){veil.hidden=false;seen=0;}
 if(!enabled)$('phase').textContent=!s.power?'面板休眠':s.aqua==='submitted'?'正在进入 Finder 桌面…':s.aqua==='waiting'?'正在启动 macOS · 等待自动登录…':'正在连接面板…';
 }catch(e){enabled=false;seen=0;veil.hidden=false;$('phase').textContent='连接中断，正在重试…';}
 setTimeout(poll,1000);
}
poll();
</script></body></html>"""

SUPPORT=r'''
from pathlib import Path
import re
_WS_ROOT=Path('/tmp/wsm15panel')
def phase():
    try:
        result=json.loads((_WS_ROOT/'gate.json').read_bytes())['phase']
        return result if result in ('waiting','manual','submitted','desktop') else 'waiting'
    except (KeyError,ValueError,OSError):
        return 'waiting'

def metal_status():
    try:
        p=_WS_ROOT/'metal-state.json'
        if p.is_symlink() or p.stat().st_size>1200:return None
        data=json.loads(p.read_bytes())
        if data.get('mode') not in ('verify','adaptive','active'):return None
        fields=('opportunities','taken','software','checks','learned','dynamic','submits','ticks','frequency','errors','revision')
        if not all(type(data[x]) is int and 0<=data[x]<1<<63 for x in fields):return None
        data.setdefault('memo',0)
        fields=(*fields,'memo')
        if type(data['memo']) is not int or data['memo']<0:return None
        if data['opportunities']!=data['taken']+data['software']+data['memo'] or not data['frequency']:return None
        if int(Path('/opt/wsm/md/revision').read_text())!=data['revision']:return None
        if data['taken'] and (data['submits']==0 or data['ticks']==0):return None
        return dict(mode=data['mode'],**{x:data[x] for x in fields})
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        return None

def deliver(bridge,data):
    # A complete keyboard chord is always released, even when focus leaves the tab.
    kind=data.get('kind')
    def integer(k,hi):
        v=data.get(k)
        if type(v) is not int or not 0<=v<=hi:raise InvalidControl('invalid integer')
        return v
    if kind=='chord':
        key=integer('key',82)
        mods=integer('mods',15)
        if not (4<=key<=56 or 74<=key<=82):raise InvalidControl('invalid key')
        group=[224+i for i in range(4) if mods & (1<<i)]+[key]
        payload=b''.join(struct.pack('<4sIIII',b'IDKY',7,k,down,0)
                         for down,ks in [(1,group),(0,group[::-1])] for k in ks)
    elif kind in ('press','motion','release'):
        mask=integer('mask',7)
        if kind=='release' and mask!=0: raise InvalidControl('invalid release')
        if 'x' not in data or 'y' not in data:raise InvalidControl('missing position')
        payload=struct.pack('<4sIIff',b'IDPT',mask,1,control_number(data,'x',0,0,1),control_number(data,'y',0,0,1))
    elif kind=='wheel':
        payload=struct.pack('<4sffII',b'IDCR',control_number(data,'dy',0,-8,8),control_number(data,'dx',0,-8,8),0,0)
    else:raise InvalidControl('invalid operation')
    with bridge.input_lock:
        if not bridge.send_raw(payload):return False
        if kind in ('press','release','wheel'):
            with bridge.lock:
                n=bridge.frames
            with (_WS_ROOT/'controls.jsonl').open('a') as file:
                print(json.dumps(dict(action=kind,frame=n,utc=time.time())),file=file)
        return True
'''

def augment(original):
    src=original.decode('utf8')
    start=src.index('HTML_PAGE = ')
    end=src.index('KEY_CODES = ',start)
    src=src[:start]+'HTML_PAGE = '+repr(HTML)+'\n\n'+SUPPORT+'\n'+src[end:]
    def once(a,b):
        nonlocal src
        if src.count(a)!=1:raise RuntimeError('panel source version mismatch: '+a[:36])
        src=src.replace(a,b)
    once('class Handler(BaseHTTPRequestHandler):', '''class Handler(BaseHTTPRequestHandler):
        def end_headers(self):
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Frame-Options','DENY')
            self.send_header('Referrer-Policy','no-referrer')
            super().end_headers()
        def local_view(self):
            return bool(re.fullmatch(r'(?:localhost|127\\.0\\.0\\.1)(?::[0-9]{1,5})?',self.headers.get('Host','').lower()))''')
    once('                with bridge.lock:\n                    jpg = bridge.jpeg\n                    wsm_seq = bridge.frames', """                after = self.headers.get("X-WSM-After")
                with bridge.cond:
                    if after is not None and after == str(bridge.frames):
                        bridge.cond.wait_for(lambda: after != str(bridge.frames),timeout=1.25)
                    jpg = bridge.jpeg
                    wsm_seq = bridge.frames
                if after is not None and after == str(wsm_seq):
                    self.send_response(HTTPStatus.NO_CONTENT)
                    self.end_headers()
                    return""")
    once('        def do_GET(self):' ,'''        def do_GET(self):
            if not self.local_view() or self.headers.get("Sec-Fetch-Site") in ("cross-site","same-site"):
                self.send_error(HTTPStatus.FORBIDDEN);return''')
    once('"frames": bridge.frames,','"frames": bridge.frames, "aqua": phase(), "metal": metal_status(),')
    once('            if not self._same_origin_ok():', '''            if not self.local_view() or not self._same_origin_ok() or not self.headers.get('Origin') or phase() not in ('desktop','manual'):''')
    a=src.index('                if self.path == "/api/touch":')
    b=src.index('            except InvalidControl as e:',a)
    src=src[:a]+'''                if self.path != "/api/hid":
                    self.send_error(HTTPStatus.NOT_FOUND);return
                if not deliver(bridge,data):
                    self.send_error(HTTPStatus.SERVICE_UNAVAILABLE);return
'''+src[b:]
    once('MAX_CONTROL_BODY = 1 << 20','MAX_CONTROL_BODY = 1024')
    return src.encode('utf-8')
