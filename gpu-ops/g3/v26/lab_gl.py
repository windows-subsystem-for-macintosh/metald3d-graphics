#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""WSM-only, off-network WebGL workload: real offscreen and visible guest browser draw/readback."""
import time,json,re
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
report=Path('/tmp/wsm15panel/webgl.jsonl')
html=r'''<!doctype html><meta charset="utf-8"><title>WSM | WebGL check</title>
<style>body{margin:0;text-align:center;background:#f4f5f8;color:#142543;font-family:-apple-system}
h1{margin:35px 0 7px}p{font:15px ui-monospace}canvas{width:560px;height:340px;border-radius:12px;background:#233353;box-shadow:0 8px 30px #00184922}small{display:block;margin:21px;font-size:15px}</style>
<h1>WSM / GPU workload</h1><p id="title">Checking WebGL in the guest browser</p>
<canvas width="560" height="340" id="scene"></canvas>
<small id="msg">Local WebGL test. No network resources.</small>
<script>
const notify=(...v)=>fetch('/m/'+v.join('/'),{cache:'no-store'}).catch(()=>{});
const title=document.querySelector('#title'),msg=document.querySelector('#msg');
const opts={alpha:false,antialias:false,depth:false,stencil:false,preserveDrawingBuffer:true};
const screenCanvas=document.querySelector('#scene');
let gl=screenCanvas.getContext('webgl2',opts),ver=gl?2:0;
if(!gl){gl=screenCanvas.getContext('webgl',opts);if(gl)ver=1}
notify(0,ver);
function build(type,src){
 const h=gl.createShader(type);
 gl.shaderSource(h,src);gl.compileShader(h);
 if(!gl.getShaderParameter(h,gl.COMPILE_STATUS))throw new Error('Shader compilation failed');
 return h;
}
function run(){
 if(!gl){title.innerText='WebGL unavailable';notify(1,0);return}
 title.innerText='WebGL '+ver+' / 560 × 340';
 screenCanvas.addEventListener('webglcontextlost',e=>{title.innerText='Context lost';notify(2,ver)});
 const p=gl.createProgram(),vs=gl.VERTEX_SHADER,ps=gl.FRAGMENT_SHADER;
 gl.attachShader(p,build(vs,'attribute vec2 position; void main(){gl_Position=vec4(position,0.,1.);}'));
 gl.attachShader(p,build(ps,'precision highp float;uniform vec4 tint;void main(){gl_FragColor=tint;}'));
 gl.bindAttribLocation(p,0,'position');gl.linkProgram(p);
 if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw new Error('Program link failed');
 gl.useProgram(p);
 gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());gl.enableVertexAttribArray(0);
 gl.vertexAttribPointer(0,2,gl.FLOAT,false,0,0);
 const u=gl.getUniformLocation(p,'tint');
 function draw(x){
   gl.clearColor(18/255,38/255,65/255,1);gl.clear(gl.COLOR_BUFFER_BIT);
   gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-.75+x,-.6,.75+x,-.6,x,.8]),gl.DYNAMIC_DRAW);
   gl.uniform4f(u,23/255,211/255,175/255,1);
   gl.drawArrays(gl.TRIANGLES,0,3);
 }
 draw(0);
 const px=new Uint8Array(4),bg=new Uint8Array(4);
 gl.readPixels(280,170,1,1,gl.RGBA,gl.UNSIGNED_BYTE,px);
 gl.readPixels(2,2,1,1,gl.RGBA,gl.UNSIGNED_BYTE,bg);
 const error=gl.getError();
 notify(3,ver,error,...px,...bg);
 msg.innerText='Center RGBA: '+Array.from(px).join(', ')+'   /   error: '+error;
 let start=performance.now(),count=0;
 function frame(t){
    draw(.18*Math.sin((t-start)*.003));count++;
    if(t-start<12000)requestAnimationFrame(frame);
    else {draw(0);notify(4,ver,Math.round(t-start),count,gl.getError());}
 }
 if(error===0&&px[1]===211)requestAnimationFrame(frame);
}
try{run()}catch(e){title.innerText='WebGL workload failed';notify(5,ver)}
</script>'''
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def do_GET(self):
        if self.headers.get("Host")!="127.0.0.1:8788":return self.send_error(403)
        if self.path=='/':
            self.reply(200,html.encode())
        elif re.fullmatch(r'/m(/[0-9]{1,7}){2,12}',self.path):
            if not report.exists() or report.stat().st_size<64000:
                with report.open('a') as f:print(json.dumps({'time':time.time(),'values':[int(s) for s in self.path.split('/')[2:]]}),file=f)
            self.reply(204,b'')
        else:self.reply(404,b'')
    def reply(self,code,data):
        self.send_response(code);self.send_header('Content-Type','text/html;charset=utf-8')
        self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers();self.wfile.write(data)
with ThreadingHTTPServer(('127.0.0.1',8788),Handler) as server:server.serve_forever()
