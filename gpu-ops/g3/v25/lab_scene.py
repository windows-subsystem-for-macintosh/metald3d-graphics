#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generated local light-field workload. Neither this page nor its shader is in the seeding set."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import json,re,time
file=Path('/tmp/wsm15panel/scene.jsonl')
html=r'''<!doctype html><meta charset="utf-8"><title>WSM | Light field</title>
<style>
html,body{margin:0;color:#dbe7fb;background:#080e25;font-family:-apple-system,BlinkMacSystemFont,sans-serif}
main{margin:auto;width:896px;max-width:96%}header{display:flex;align-items:center;justify-content:space-between;padding:26px 0 20px;font-size:23px}
small{letter-spacing:2px;font:14px ui-monospace,monospace;color:#9ff2de}
canvas{width:100%;height:auto;border-radius:12px;display:block;box-shadow:0 0 0 1px #36516b}
p{font-size:15px;color:#afc3de;margin-top:17px}
</style>
<main><header><b>WSM &nbsp; / &nbsp; Light field</b><small id="info">WebGL 2 · 896 × 448</small></header>
<canvas id="view" width="896" height="448"></canvas><p id="result">Local material test · 24 lights · a single full-screen triangle per frame</p></main>
<script>
const msg=document.querySelector("#result"),view=document.querySelector("#view");
const report=(...values)=>fetch('/m/'+values.join('/'),{cache:'no-store'}).catch(()=>{});
const gl=view.getContext('webgl2',{alpha:false,depth:false,stencil:false,antialias:false,preserveDrawingBuffer:true});
function create(kind,src){
 const s=gl.createShader(kind);gl.shaderSource(s,src);gl.compileShader(s);
 if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error('shader');
 return s;
}
const fmt=x=>x.toFixed(6);
function shader(){
 let source='precision highp float;uniform vec2 phase;void main(){vec2 p=gl_FragCoord.xy/vec2(448.)-vec2(1.,.5);vec3 k=vec3(.01,.025,.11);';
 for(let i=0;i<24;i++){
  const t=i/24*Math.PI*2;
  const x=fmt(.68*Math.sin(t)),y=fmt(.31*Math.cos(2*t));
  const dx=fmt(.12*Math.cos(3*t)),dy=fmt(.2*Math.sin(3*t));
  const a=fmt(.06+.84*(.5+.5*Math.sin(t))),b=fmt(.19+.62*(.5+.5*Math.cos(3*t))),c=fmt(.8-.55*Math.cos(2*t));
  source+='{vec2 v=p-vec2('+x+','+y+')-mat2('+dx+','+dy+','+dy+','+dx+')*phase;float d=dot(v,v);float z=.6/(1.+245.*d);k+=vec3('+a+','+b+','+c+')*(z+max(0.,.67-1550.*d));}';
 }
 return source+'gl_FragColor=vec4(k,1.);}';
}
function run(){
 if(!gl)throw Error('WebGL 2');
 const prog=gl.createProgram();
 gl.attachShader(prog,create(gl.VERTEX_SHADER,'attribute vec2 position; void main(){gl_Position=vec4(position,0.,1.);}'));
 gl.attachShader(prog,create(gl.FRAGMENT_SHADER,shader()));
 gl.bindAttribLocation(prog,0,'position');gl.linkProgram(prog);
 if(!gl.getProgramParameter(prog,gl.LINK_STATUS))throw Error('link');
 gl.useProgram(prog);
 gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());
 gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),gl.STATIC_DRAW);
 gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,2,gl.FLOAT,false,0,0);
 const u=gl.getUniformLocation(prog,'phase');
 function draw(t){
  gl.uniform2f(u,Math.sin(t),Math.cos(t));gl.drawArrays(gl.TRIANGLES,0,3);
 }
 draw(0);
 const p=new Uint8Array(4);
 gl.readPixels(448,224,1,1,gl.RGBA,gl.UNSIGNED_BYTE,p);report(0,gl.getError(),...p);
 let start=0,n=0,last=0,dt=[];
 function frame(now){
  if(!start)start=now;
  if(last)dt.push(Math.round(now-last));
  last=now;
  draw((now-start)*.0021);n++;
  if(now-start<12000)requestAnimationFrame(frame);
  else{
    gl.finish();const err=gl.getError();
    dt.sort((a,b)=>a-b);
    report(1,Math.round(now-start),n,dt[Math.floor(dt.length*.95)]||0,err);
    msg.innerText='WebKit animation callbacks: '+n+' · elapsed '+((now-start)/1000).toFixed(2)+' s · GL error '+err;
    draw(0);
  }
 }
 requestAnimationFrame(frame);
}
try{run()}catch(e){msg.innerText='Workload not supported: '+e.message;report(2,1)}
</script>'''
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        if self.headers.get("Host")!="127.0.0.1:8789":return self.send_error(403)
        if self.path=='/':return self.reply(200,html.encode())
        if re.fullmatch(r'/m(/[0-9]{1,7}){2,8}',self.path):
            if not file.exists() or file.stat().st_size<64000:
                with file.open('a') as out:print(json.dumps(dict(time=time.time(),values=[int(k) for k in self.path.split('/')[2:]])),file=out)
            return self.reply(204,b'')
        self.reply(404,b'')
    def reply(self,code,data):
        self.send_response(code);self.send_header('Content-Type','text/html;charset=utf-8')
        self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers()
        if data:self.wfile.write(data)
with ThreadingHTTPServer(('127.0.0.1',8789),Handler) as server:server.serve_forever()
