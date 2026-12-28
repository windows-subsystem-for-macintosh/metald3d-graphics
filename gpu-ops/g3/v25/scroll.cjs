/* SPDX-License-Identifier: GPL-3.0-or-later */
// Run only against an already opened WSM test page. Counts observed changes to the
// guest page's color stripe, not mouse events, HTTP callbacks or the host compositor.
const {chromium}=require("playwright");
const fs=require("node:fs"), path=require("node:path"), assert=require("node:assert/strict");
const [label,seconds="6",cycles="3"]=process.argv.slice(2), run=process.env.WSM_RUN;
assert(/^wsm-g3-v25-\d{8}-\d{6}-[a-f0-9]{6}$/.test(run));
assert(/^[a-z0-9-]+$/.test(label)&&+seconds<=15&&+cycles<=8);
const dir=path.resolve(__dirname,"../../../wsm-logs",run,"bench");fs.mkdirSync(dir,{recursive:true});
const file=path.join(dir,label+'.json');assert(!fs.existsSync(file));
const stats=items=>{let sorted=items.slice().sort((a,b)=>a-b);const p=q=>sorted[Math.max(0,Math.ceil(sorted.length*q)-1)]||0;
 return {count:sorted.length,p50:+p(.5).toFixed(1),p95:+p(.95).toFixed(1),max:+p(1).toFixed(1)}};
(async()=>{
const b=await chromium.launch({headless:true,...fs.existsSync(chromium.executablePath())?{}:{channel:"msedge"}});
const log={run,label,mode:"scroll",rounds:[],errors:[],start:new Date().toISOString(),browser:b.version()};
try{
 const p=await b.newPage({viewport:{width:1440,height:940},deviceScaleFactor:1});
 p.on('pageerror',e=>log.errors.push(e.message));
 p.on('response',r=>{if(r.url().endsWith('/api/hid')&&r.status()!==204)log.errors.push('hid '+r.status())});
 if(process.env.WSM_HTML_TEST){
   const data=require('child_process').execFileSync(process.env.WSM_HTML_TEST,['-B','-c','import sys,viewer;sys.stdout.buffer.write(viewer.HTML.encode())']);
   await p.route('http://127.0.0.1:18081/',r=>r.fulfill({contentType:'text/html; charset=utf-8',body:data}));
   log.devClient=true;
 }
 await p.goto('http://127.0.0.1:18081/',{waitUntil:'domcontentloaded'});
 await p.waitForFunction(()=>document.querySelector('#veil').hidden&&document.querySelector('#screen').dataset.frame>0,undefined,{timeout:15000});
 const screen=p.locator('#screen'), box=await screen.boundingBox();
 assert.equal(box.width,1280);assert.equal(box.height,800);
 await p.waitForFunction(()=>{
  // Dark sticky header and left page edge identify this local page; a generic
  // macOS desktop or a still-loading Safari start page is not a trial.
  let x=document.querySelector('#screen').getContext('2d');
  const color=(xx,yy)=>Array.from(x.getImageData(xx,yy,1,1).data);
  let h=color(680,112),p=color(52,234);
  return h[2]>50&&h[2]<88&&h[0]<40&&h[1]<55&&p[0]>228&&p[1]>228&&p[2]>228;
 },undefined,{timeout:20000});
 const shot=async tag=>await p.screenshot({path:path.join(dir,label+'-'+tag+'.png')});
 const status=async()=>await p.evaluate(async()=>await (await fetch('/api/status',{cache:'no-store'})).json());
 const begin=await status();assert(begin.aqua==='desktop'&&begin.connected&&begin.power);
 await p.mouse.move(box.x+610,box.y+461);await screen.press('Home');await p.waitForTimeout(1200);await shot('before');
 await p.evaluate(()=>{
  const c=document.querySelector('#screen'), stripe=document.createElement('canvas');stripe.width=7;stripe.height=144;
  const x=stripe.getContext('2d',{willReadFrequently:true});let prev=null,seq=0;window.timeline=[];
  function update(){
   if(seq!==Number(c.dataset.frame)){
    seq=Number(c.dataset.frame);
    x.drawImage(c,170,180,210,498,0,0,7,144);
    const d=x.getImageData(0,0,7,144).data;let diff=0,color=0;
    for(let i=0;i<d.length;i+=4){
      if(Math.max(d[i],d[i+1],d[i+2])-Math.min(d[i],d[i+1],d[i+2])>45)color++;
      if(prev)for(let j=0;j<3;j++)diff+=Math.abs(d[i+j]-prev[i+j])
    }
    window.timeline.push({t:performance.now(),seq,d:+(diff/(7*144*3)).toFixed(3),color});
    prev=d;
   }
   requestAnimationFrame(update);
  } update();
 });
 assert((await p.evaluate(()=>window.timeline.at(-1).color))>120,'No familiar test card/stripe in viewport');
 for(let i=0;i<+cycles;i++){
  if(i){await screen.press('Home');await p.waitForTimeout(1250)}
  const r={initial:await status(),utc:new Date().toISOString(),sent:0};
  const t0=performance.now();
  while(performance.now()<t0+seconds*1000){
   await p.mouse.wheel(0,120);r.sent++;
   let delay=t0+r.sent*1000/24-performance.now();
   if(delay>0)await p.waitForTimeout(delay)
  }
  r.ms=performance.now()-t0;
  r.endUTC=new Date().toISOString();
  const rev=await p.evaluate(ms=>{const n=performance.now();return timeline.filter(s=>s.t>=n-ms&&s.t<=n)},r.ms);
  r.samples=rev;r.final=await status();
  const moved=rev.filter(s=>s.d>1);
  r.motion=moved.length;r.frames=rev.length;r.fps=moved.length*1000/r.ms;r.intervals=moved.slice(1).map((s,j)=>s.t-moved[j].t);
  log.rounds.push(r);console.log('round',i,r.sent,'wheels, moving',r.motion,'of',r.frames,'frames:',r.fps.toFixed(2),'fps');
  await p.waitForTimeout(980);
  if(i===0)await shot('after');
 }
 const secs=log.rounds.reduce((t,r)=>t+r.ms,0)/1000;
 log.fps=log.rounds.reduce((n,r)=>n+r.motion,0)/secs;
 log.ifms=stats(log.rounds.flatMap(r=>r.intervals));
 log.finish=new Date().toISOString();console.log(label,log.fps.toFixed(3),log.ifms,log.errors);
 assert.equal(log.errors.length,0);assert(log.rounds.every(r=>r.motion>4));
}finally{
 fs.writeFileSync(file,JSON.stringify(log,null,2));await b.close()
}
})().catch(e=>{console.error(e);process.exitCode=1});
