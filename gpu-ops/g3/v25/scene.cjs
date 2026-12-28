/* SPDX-License-Identifier: GPL-3.0-or-later */
// Measures material changes to the *visible* guest canvas, distinct from WebKit RAF counts.
const {chromium}=require('playwright'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const run=process.env.WSM_RUN,label=process.argv[2];
assert(/^wsm-g3-v25-\d{8}-\d{6}-[0-9a-f]{6}$/.test(run)&&/^[a-z0-9-]{1,64}$/.test(label));
const dir=path.resolve(__dirname,'../../../wsm-logs',run,'bench');
fs.mkdirSync(dir,{recursive:true});
const file=path.join(dir,label+'.json');assert(!fs.existsSync(file));
const log={run,label,mode:'scene',errors:[],rounds:[]};
(async()=>{
 const b=await chromium.launch({headless:true,...fs.existsSync(chromium.executablePath())?{}:{channel:'msedge'}});
 log.browser=b.version();
 try{
 const page=await b.newPage({viewport:{width:1440,height:940},deviceScaleFactor:1});
 page.on('pageerror',e=>log.errors.push(e.message));
 page.on('response',r=>{if(r.url().endsWith('/api/hid')&&r.status()!==204)log.errors.push('hid '+r.status())});
 await page.goto('http://127.0.0.1:18081/',{waitUntil:'domcontentloaded'});
 await page.waitForFunction(()=>document.querySelector('#veil').hidden&&document.querySelector('#screen').dataset.frame>0,undefined,{timeout:12000});
 const status=()=>page.evaluate(async()=>await (await fetch('/api/status',{cache:'no-store'})).json());
 const screen=page.locator('#screen');
 const show=await status();assert(show.aqua==='desktop'&&show.width===1280&&show.height===800);
 await page.mouse.move(110,180);await page.waitForTimeout(500);
 await page.evaluate(()=>{
   const canvas=document.querySelector('#screen'), clip=document.createElement('canvas');
   clip.width=64;clip.height=32;
   const ctx=clip.getContext('2d',{willReadFrequently:true});let last=0,prev=null;
   window.points=[];
   function poll(){
    let seq=Number(canvas.dataset.frame);
    if(seq!==last){
      last=seq;
      ctx.drawImage(canvas,192,156,896,448,0,0,64,32);
      const data=ctx.getImageData(0,0,64,32).data;
      let diff=0,lit=0,dark=0;
      for(let k=0;k<data.length;k+=4){
        if(data[k+2]>135&&data[k+2]>data[k+1])lit++;
        if(data[k+1]<60&&data[k+2]>20)dark++;
        if(prev)for(let j=0;j<3;j++)diff+=Math.abs(data[k+j]-prev[k+j]);
      }
      points.push({t:performance.now(),seq,diff:+(diff/(64*32*3)).toFixed(2),dark,lit});
      prev=data;
    }
    requestAnimationFrame(poll);
   }poll();
 });
 const initial=await page.evaluate(()=>points.at(-1));console.log('initial',initial);
 assert(initial.dark>350&&initial.lit>60,'light field not visible');
 await page.screenshot({path:path.join(dir,label+'-before.png')});
 const stamp=await page.evaluate(()=>performance.now());
 await screen.press('Control+r');
 await page.waitForFunction(t=>points.filter(p=>p.t>t&&p.dark>350&&p.lit>60&&p.diff>1).length>=4,stamp,{timeout:15000});
 log.utc=new Date().toISOString();
 const r={initial:await status(),sent:0};
 const t=await page.evaluate(()=>performance.now());
 await page.waitForTimeout(10000);
 const snap=await page.evaluate(()=>({points,now:performance.now()}));
 r.ms=snap.now-t;r.samples=snap.points.filter(s=>s.t>t);r.frames=r.samples.length;
 let live=r.samples.filter(s=>s.diff>1&&s.lit>60&&s.dark>350);
 r.motion=live.length;r.intervals=live.slice(1).map((s,i)=>s.t-live[i].t);
 r.fps=1000*r.motion/r.ms;
 r.final=await status();
 log.rounds.push(r);log.fps=r.fps;
 log.endUTC=new Date().toISOString();
 await page.screenshot({path:path.join(dir,label+'-after.png')});
 await page.waitForTimeout(2600);
 console.log('visible fps',r.fps,'moving',r.motion,'frames',r.frames,log.errors);
 assert(r.motion>10);assert.equal(log.errors.length,0);
 }finally{fs.writeFileSync(file,JSON.stringify(log,null,2));await b.close();}
})().catch(e=>{log.errors.push(e.message);fs.writeFileSync(file,JSON.stringify(log,null,2));console.error(e);process.exitCode=1});
