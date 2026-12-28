/* SPDX-License-Identifier: GPL-3.0-or-later */
// Only in an opt-in isolated guest. Raw counts describe in-memory ingestion, not visible FPS.
const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const {execFileSync}=require('node:child_process');
const {chromium}=require('playwright');
const [kind,stem,order]=process.argv.slice(2),run=process.env.WSM_RUN;
assert(/^wsm-g3-v26-\d{8}-\d{6}-[a-f0-9]{6}$/.test(run));
assert(['scroll','drag'].includes(kind)&&/^[a-z0-9-]+$/.test(stem)&&['a','b','abba','baab','abbabaab'].includes(order));
const dir=path.resolve(__dirname,'../../wsm-logs',run,'display');
fs.mkdirSync(dir,{recursive:true});
const url='http://127.0.0.1:18081/';
(async()=>{
 const b=await chromium.launch({headless:true,...fs.existsSync(chromium.executablePath())?{}:{channel:'msedge'}});
 try{
  const p=await b.newPage({viewport:{width:1440,height:940},deviceScaleFactor:1});
  const errors=[];p.on('pageerror',e=>errors.push(e.message));
  p.on('response',r=>{if(r.url().endsWith('/api/hid')&&r.status()!==204)errors.push('input '+r.status())});
  await p.addInitScript(()=>{
    const original=window.fetch.bind(window);
    const seen=new Map();window.drawdata=[];
    window.fetch=async(...args)=>{
     const r=await original(...args);
     const info=r.headers.get('X-WSM-Stamp');
     if(info)seen.set(Number(r.headers.get('X-WSM-Frame')),{info:info.split(',').map(t=>Number(t)/1e6),head:performance.now()});
     return r;
    };
    document.addEventListener('wsmframe',e=>{
     const n=Number(e.target.dataset.frame);const entry=seen.get(n);
     if(entry){
       entry.canvas=performance.now();entry.seq=n;
       requestAnimationFrame(()=>{entry.next=performance.now()});
       drawdata.push(entry);seen.delete(n);
     }
    },true);
  });
  await p.goto(url,{waitUntil:'domcontentloaded'});
  await p.waitForFunction(()=>document.querySelector('#veil').hidden&&document.querySelector('#screen').dataset.frame>0,undefined,{timeout:15000});
  const screen=p.locator('#screen'),box=await screen.boundingBox();
  assert(box.width===1280&&box.height===800);
  const status=()=>p.evaluate(async()=>await(await fetch('/api/status',{cache:'no-store'})).json());
  const calibration=()=>p.evaluate(async()=>{
      const pairs=[];
      for(let i=0;i<15;i++){
        const begin=performance.now();
        const stat=await (await fetch('/api/status',{cache:'no-store'})).json();
        const end=performance.now();
        pairs.push({rtt:end-begin,delta:stat.scanout.source_clock-(begin+end)/2});
      }
      return pairs.sort((a,b)=>a.rtt-b.rtt).slice(0,3);
  });
  const wait=t=>p.waitForTimeout(Math.max(t,0));
  const move=(x,y)=>p.mouse.move(box.x+x,box.y+y);
  const windowLeft=()=>p.evaluate(()=>{
    const c=document.querySelector('#screen').getContext('2d');
    const d=c.getImageData(0,162,1280,1).data;
    let best=-1,n=0,k=0;
    for(let x=0;x<1280;x+=4){
      if(Math.min(...d.slice(x*4,x*4+3))>205){k++;if(k>n){n=k;best=x-(k-1)*4}}else k=0;
    }
    return n>124?best:null;
  });
  for(const [i,letter] of [...order].entries()){
    const mode=letter==='a'?'web':'raw';
    const name=stem+'-'+(i+1)+'-'+letter,file=path.join(dir,name+'.json');
    assert(!fs.existsSync(file));
    const s=await status();
    assert(s.connected&&s.power&&s.aqua==='desktop'&&Number.isFinite(s.scanout.source_clock)&&!s.scanout.errors&&s.metal.taken>0);
    if(kind==='scroll'){
      await move(610,461);await screen.press('Home');await wait(1300);
      assert(await p.evaluate(()=>{let x=document.querySelector('#screen').getContext('2d');const [r,g,b]=x.getImageData(680,112,1,1).data;return r<40&&g<55&&b>50&&b<88}),'Scroll page expected');
    }else{
      assert(Math.abs((await windowLeft())-320)<55,'Finder not centered');
      await move(660,56);await wait(200);await p.mouse.down();await wait(320);
    }
    let setup;
    try{
      const prior=await calibration();
      assert(prior[0].rtt<100&&Number.isFinite(prior[0].delta));
      const rec=execFileSync('wsl.exe',['-d','Ubuntu-24.04','--','python3','-B','screen_control.py',run,kind,mode,name],{cwd:__dirname,encoding:'utf8',windowsHide:true,timeout:16500});
      const cfg=JSON.parse(rec);assert(cfg.kind===kind&&cfg.name===name);
      const offset=prior[0].delta;
      const t0=cfg.start_ns/1e6-offset;
      await wait(t0-100-await p.evaluate(()=>performance.now()));
      const left=await status();
      const basePlay=await p.evaluate(()=>performance.now());
      const base=performance.now();
      const elapsed=()=>performance.now()-base+basePlay-t0;
      assert(Math.abs(elapsed())<220,'start missed');
      let sent=0;
      const rate=kind==='scroll'?24:60;
      const begin=elapsed();
      while(elapsed()<6100){
        const t=elapsed();
        if(kind==='scroll')await p.mouse.wheel(0,120);
        else await move(660+Math.round(225*Math.sin(t*Math.PI/1000)),56);
        sent++;
        const pause=begin+sent*1000/rate-elapsed();
        if(pause>0)await wait(pause);
      }
      await wait(6250-elapsed());
      const high=await status();
      await wait(6570-elapsed());
      setup={run,name,kind,mode,cfg,prior,left,high,begin,sent,rate};
      if(kind==='drag'){await move(660,56);await wait(480)}
      else{await p.mouse.wheel(0,80);await wait(320)}
    }finally{
      if(kind==='drag')await p.mouse.up();
    }
    await wait(760);
    const end=await status();
    assert(end.connected&&end.power&&end.aqua==='desktop'&&end.metal.errors===0);
    const post=await calibration();
    const rows=await p.evaluate(({start_ns,end_ns})=>drawdata.filter(v=>v.info[0]>=start_ns/1e6&&v.info[0]<=end_ns/1e6),setup.cfg);
    Object.assign(setup,{post,rows,end,errors:[...errors]});
    fs.writeFileSync(file,JSON.stringify(setup,null,2));
    await p.screenshot({path:path.join(dir,name+'-return.png')});
    console.log(name,mode,'input',setup.sent,'client frames',rows.length,'raw-only',setup.high.scanout.sink_calls-setup.left.scanout.sink_calls,'RTT',setup.prior[0].rtt.toFixed(2),'end',end.frames);
    assert(!errors.length&&end.frames>setup.left.frames&&setup.high.metal.taken>setup.left.metal.taken);
    if(mode==='raw')assert(setup.high.scanout.sink_calls-setup.left.scanout.sink_calls>10&&rows.length===0);
    else assert(rows.length>10&&setup.high.scanout.sink_calls===setup.left.scanout.sink_calls);
   }
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
