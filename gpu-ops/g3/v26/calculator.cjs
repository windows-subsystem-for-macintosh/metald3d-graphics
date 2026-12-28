/* SPDX-License-Identifier: GPL-3.0-or-later */
// Track Calculator's two colored window buttons. Refuse input if they are not
// visible in the expected active window. Mouse coordinates alone do not count.
const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const [label,seconds='6',cycles='2']=process.argv.slice(2),run=process.env.WSM_RUN;
assert(/^wsm-g3-v26-\d{8}-\d{6}-[0-9a-f]{6}$/.test(run));
assert(/^[a-z0-9-]{1,60}$/.test(label)&&[4,6].includes(+seconds)&&[1,2].includes(+cycles));
const dir=path.resolve(__dirname,'../../../wsm-logs',run,'bench');
fs.mkdirSync(dir,{recursive:true});
const file=path.join(dir,label+'.json');assert(!fs.existsSync(file));
const log={run,label,mode:'calculator',rounds:[],errors:[],start:new Date().toISOString()};
(async()=>{
 const browser=await chromium.launch({headless:true,...(fs.existsSync(chromium.executablePath())?{}:{channel:'msedge'})});
 log.browser=browser.version();
 try{
  const page=await browser.newPage({viewport:{width:1440,height:940},deviceScaleFactor:1});
  page.on('pageerror',e=>log.errors.push(e.message));
  page.on('response',r=>{if(r.url().endsWith('/api/hid')&&r.status()!==204)log.errors.push('hid '+r.status())});
  await page.goto('http://127.0.0.1:18081/',{waitUntil:'domcontentloaded'});
  await page.waitForFunction(()=>document.querySelector('#veil').hidden&&document.querySelector('#screen').dataset.frame>0,undefined,{timeout:12000});
  const status=()=>page.evaluate(async()=>await(await fetch('/api/status',{cache:'no-store'})).json());
  const box=await page.locator('#screen').boundingBox();
  assert(box.width===1280&&box.height===800);
  const initial=await status();assert(initial.aqua==='desktop'&&initial.connected&&initial.power);
  const shot=tag=>page.screenshot({path:path.join(dir,label+'-'+tag+'.png')});
  await page.evaluate(()=>{
   const view=document.querySelector('#screen'),buf=document.createElement('canvas');
   buf.width=1010;buf.height=5;
   const context=buf.getContext('2d',{willReadFrequently:true});
   function position(){
    context.drawImage(view,0,298,1010,5,0,0,1010,5);
    const data=context.getImageData(0,0,1010,5).data;
    let xx=0,n=0;
    for(let y=0;y<5;y++)for(let x=22;x<800;x++){
     const k=4*(y*1010+x),q=k+23*4;
     if(data[k]<191||data[k]-data[k+1]<69||data[k+1]>150||data[k+2]>160)continue;
     if(data[q]<190||data[q+1]<133||data[q+1]-data[q+2]<50)continue;
     if(data[k-4*15]>102||data[k+4*122]>112||data[k+4*59]>112)continue;
     xx+=x;n++;
    }
    return n<14||n>100 ? null : Math.round(xx/n);
   }
   window.track=[];
   const observe=()=>{
    const t=performance.now(),seq=Number(view.dataset.frame);
    if(seq!==track.at(-1)?.seq)track.push({t,seq,x:position()});
   };
   observe();view.addEventListener('wsmframe',observe);
  });
  const wait=ms=>page.waitForTimeout(ms);
  const current=()=>page.evaluate(()=>track.at(-1));
  const move=x=>page.mouse.move(box.x+x,box.y+300);
  // Start and reset in a central band, outside the macOS left-edge snap zone.
  // Alignment and settling are never included in the timed sample.
  const centerWindow=async()=>{
   for(let attempt=0;attempt<3;attempt++){
    const x=(await current()).x;
    assert(x!==null&&x>=185&&x<=620,'Calculator not active: '+x);
    if(Math.abs(x-525)<=6)return;
    await move(x+137);await wait(180);await page.mouse.down();
    try{await wait(250);await page.mouse.move(box.x+662,box.y+300,{steps:16});await wait(650)}
    finally{await page.mouse.up()}
    await wait(800);
   }
   assert(Math.abs((await current()).x-525)<=6,'Calculator alignment failed');
  };
  await centerWindow();await shot('before');
  for(let i=0;i<+cycles;i++){
   await centerWindow();
   const base=(await current()).x;
   assert(base!==null&&base>=185&&base<=550,'Unexpected Calculator position: '+base);
   const center=base+137;
   await move(center);await wait(200);
   await page.mouse.down();
   const r={initial:await status(),sent:0,base};
   try{
    await wait(220);
    const t0=await page.evaluate(()=>performance.now());
    const c0=performance.now();
    while(performance.now()-c0<1000*seconds){
     await move(center+Math.round(150*Math.sin((performance.now()-c0)*.001*Math.PI)));
     r.sent++;
     const delay=c0+r.sent*1000/60-performance.now();
     if(delay>0)await wait(delay);
    }
    await move(center);
    const end=await page.evaluate(b=>({samples:track.filter(s=>s.t>=b),ms:performance.now()-b}),t0);
    Object.assign(r,end);await wait(520);
   } finally {await page.mouse.up()}
   await wait(920);
   r.final=await status();
   const valid=r.samples.filter(s=>s.x!==null);
   const changed=valid.filter((s,j)=>j&&Math.abs(s.x-valid[j-1].x)>1);
   r.range=[Math.min(...valid.map(s=>s.x))-base,Math.max(...valid.map(s=>s.x))-base];
   r.frames=r.samples.length;r.motion=changed.length;r.missing=r.frames-valid.length;
   r.intervals=changed.slice(1).map((s,j)=>s.t-changed[j].t);
   r.fps=r.motion*1000/r.ms;
   log.rounds.push(r);
   console.log('round',i,'motion',r.motion,'frames',r.frames,'unknown',r.missing,'range',r.range);
   assert(r.missing<=r.frames*.04&&r.range[0]<-119&&r.range[1]>119&&r.motion>12);
   r.rest=(await current()).x;
   assert(r.rest!==null&&Math.abs(r.rest-base)<35,'Unexpected titlebar release position');
  }
  log.fps=1000*log.rounds.reduce((s,r)=>s+r.motion,0)/log.rounds.reduce((s,r)=>s+r.ms,0);
  await shot('after');assert(!log.errors.length);
 }catch(e){log.errors.push(e.message);throw e}
 finally{log.finish=new Date().toISOString();fs.writeFileSync(file,JSON.stringify(log,null,2));await browser.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1});
