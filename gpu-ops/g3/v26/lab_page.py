#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Static scroll workload and WebKit timing counters. Loopback inside the disposable test container only."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re,time,json
root=Path('/tmp/wsm15panel')
html=r'''<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><meta charset="utf-8">
<title>WSM / Motion</title>
<style>
*{box-sizing:border-box}body{margin:0;font:16px -apple-system,sans-serif;background:#f2f4f6;color:#102241}
header{padding:0 6vw;color:white;background:#142343;height:56px;display:flex;align-items:center;justify-content:space-between;position:sticky;top:0;z-index:1}
header b{font-size:18px}#tag{font:13px ui-monospace,monospace}main{max-width:1080px;margin:auto;padding:30px}
h1{font-size:36px;margin:0 0 16px;letter-spacing:-1px}p{color:#426183;line-height:1.6;margin:8px 0 20px}
section{display:grid;grid-template-columns:30% 1fr;gap:32px;padding:18px;background:white;border-radius:18px;margin:16px 0;align-items:center;border:1px solid #dce2ef}
.art{position:relative;height:142px;overflow:hidden;border-radius:11px;background:linear-gradient(121deg,hsl(var(--t),80%,38%),hsl(calc(var(--t) + 40),80%,67%))}
.art:before,.art:after{content:"";position:absolute;top:-60px;left:17%;width:170px;height:160px;border:28px solid #ffffff55;border-radius:50%}
.art:after{left:48%;top:70px;border-radius:22px;transform:rotate(25deg)}article{padding-right:10px}
article b{color:#436782;letter-spacing:2px;font:13px ui-monospace,monospace}h2{margin:6px 0 0}
article p{margin:6px 0}
</style>
<header><b>MetalD3D &nbsp; / &nbsp; WSM</b><span id="tag">Safari · local scroll workload</span></header>
<main><h1>Compositing field notes</h1><p>A local browser scene. Scroll to exercise text, gradients, clipping, and a sticky header.</p>
<div id="pages"></div></main><script>
let stages=['Texture sampling','Geometry and color','Layers and clipping','Adaptive gradients','Compositing','Frame pacing'];
document.getElementById("pages").innerHTML=Array.from({length:90},(_,i)=>'<section><div class=art style="--t:'+((190+i*61)%360)+'"></div><article><b>FIELD NOTE '+String(i+1).padStart(2,'0')+'</b><h2>'+stages[i%6]+'</h2><p>Observe the edges of the moving panels and the stationary header. Each section has its own hue and sequence number.</p></article></section>').join('');
let start=0,last=0,steps=0,anim=0,id=0,ts=[],ymin=Infinity,ymax=0;
const report=(url)=>fetch('/m/'+url.join('/'),{cache:'no-store'}).catch(()=>{});
function tick(t){if(!start)return; if(anim)ts.push(Math.round(t-anim));anim=t;requestAnimationFrame(tick)}
addEventListener('scroll',()=>{
 const now=performance.now();
 if(!start){start=now;anim=0;steps=0;ts=[];ymin=Infinity;ymax=0;requestAnimationFrame(tick)}
 steps++;last=now;ymin=Math.min(ymin,scrollY);ymax=Math.max(ymax,scrollY);
 clearTimeout(id);id=setTimeout(()=>{
 ts.sort((a,b)=>a-b);
 report([1,Math.round(last-start),steps,ts.length,ts[Math.floor(ts.length*.95)]||0,Math.round(Math.max(0,ymin)),Math.round(ymax)]);
 start=0;
 },500);
},{passive:true});
report([0,innerWidth,innerHeight,devicePixelRatio*100]);
</script>'''
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*v): pass
    def do_GET(self):
        if self.headers.get('Host')!='127.0.0.1:8787':return self.send_error(403)
        if self.path=='/' or self.path=='/index.html':
            self.reply(200,html.encode())
        elif re.fullmatch('/m(?:/[0-9]{1,7}){4,8}',self.path):
            values=[int(k) for k in self.path.split('/')[2:]]
            if values[0] in (0,1):
                path=root/'webkit.jsonl'
                if not path.exists() or path.stat().st_size<250000:
                    with path.open('a') as f:print(json.dumps({'time':time.time(),'values':values}),file=f)
            self.reply(204,b'')
        else:self.reply(404,b'')
    def reply(self,status,data):
        self.send_response(status)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers()
        if data:self.wfile.write(data)
if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',8787),Handler) as httpd:httpd.serve_forever()
