/* SPDX-License-Identifier: GPL-3.0-or-later */
// Real Finder window in the loopback WSM viewer; only for an observed 1280 x 800 test session.
const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert/strict');
const run=process.env.WSM_RUN, [label,mode="drag",seconds="8",rounds="3"]=process.argv.slice(2);
assert(/^wsm-g3-v\d+-\d{8}-\d{6}-[0-9a-f]{6}$/.test(run));
const small=process.env.WSM_DPI==='1';
const dir=path.resolve(__dirname,'../../wsm-logs',run,'bench');
fs.mkdirSync(dir,{recursive:true});
assert(/^[a-z0-9-]+$/.test(label)&&!fs.existsSync(path.join(dir,label+'.json')));
const url='http://127.0.0.1:18081/';
function stats(a){
 if(!a.length)return {n:0};
 a=[...a].sort((x,y)=>x-y);
 const p=q=>+(a[Math.max(0,Math.ceil(q*a.length)-1)]).toFixed(2);
 return {n:a.length,p50:p(.5),p95:p(.95),max:p(1)};
}
(async()=>{
 const b=await chromium.launch({headless:true,...(fs.existsSync(chromium.executablePath())?{}:{channel:'msedge'})});
 const out={label,run,mode,small,utc:new Date().toISOString(),browser:b.version(),errors:[],rounds:[]};
 try{
  const page=await b.newPage({viewport:{width:1440,height:940},deviceScaleFactor:1});
  page.on('pageerror',e=>out.errors.push(e.message));
  page.on('response',r=>{if(r.url().endsWith('/api/hid')&&r.status()!=204)out.errors.push('HID '+r.status())});
  page.setDefaultTimeout(10000);
  await page.goto(url,{waitUntil:'domcontentloaded'});
  await page.waitForFunction(()=>document.querySelector('#veil').hidden&&document.querySelector('#screen').dataset.frame>0);
  const box=await page.locator('#screen').boundingBox();assert.equal(box.width,1280);assert.equal(box.height,800);
  const shot=async(l)=>page.screenshot({path:path.join(dir,label+'-'+l+'.png'),timeout:7500});
  const wait=ms=>page.waitForTimeout(ms);
  const status=()=>page.evaluate(async()=>await(await fetch('/api/status',{cache:'no-store'})).json());
  out.start=await status();assert(out.start.aqua==='desktop'&&out.start.power&&out.start.connected);
  await page.evaluate((small)=>{
    const img=document.getElementById('screen'),c=document.createElement('canvas');
    c.width=320;c.height=24;
    const ctx=c.getContext('2d',{willReadFrequently:true});
    window.samples=[];window.clicks=[];
    const avg=(x,y)=>{let d=ctx.getImageData(x,y,6,3).data,s=0;for(let i=0;i<d.length;i+=4)s+=d[i];return Math.round(s/(d.length/4))};
    function observe(){
      // Sample a narrow toolbar/content stripe and the two sidebar highlight regions.
      const t=performance.now(), seq=+img.dataset.frame;
      ctx.drawImage(img,0,small?161:374,1280,small?4:8,0,0,320,2);
      if(!small)ctx.drawImage(img,90,447,105,11,0,5,105,4);
      if(!small)ctx.drawImage(img,90,511,105,11,0,10,105,4);
      if(!small)ctx.drawImage(img,580,99,160,23,0,16,60,7);
      const d=ctx.getImageData(0,0,320,1).data;
      let l=0,r=319;
      while(l<319&&d[l*4]<218)l++;
      while(r>0&&d[r*4]<218)r--;
      if(small){
        let longest=0,pos=0,start=-1;
        for(let i=0;i<=320;i++){
          let bright=i<320&&Math.min(d[i*4],d[i*4+1],d[i*4+2])>205;
          if(bright&&start<0)start=i;
          if(!bright&&start>=0){
            if(i-start>longest){longest=i-start;pos=start}
            start=-1;
          }
        }
        if(longest<125){window.samples.push({t,seq,x:9999,a:0,b:0,title:0});return}
        let left=pos*4;
        ctx.drawImage(img,left+124,224,10,6,0,5,105,4);
        ctx.drawImage(img,left+124,256,10,6,0,10,105,4);
        ctx.drawImage(img,left+305,48,65,16,0,16,60,7);
        l=pos;
      }
      const middle=y=>{const d=ctx.getImageData(0,y,105,3).data,a=[];for(let i=0;i<d.length;i+=4)a.push(d[i]);a.sort((x,y)=>x-y);return a[186]};
      window.samples.push({t,seq,x:small?l*4-320:l>1?l*4:r<318?(r-319)*4:0,a:middle(5),b:middle(10),title:avg(35,16)});
    }
    img.addEventListener(img.tagName==='CANVAS'?'wsmframe':'load',observe);
    img.addEventListener('pointerdown',()=>window.clicks.push(performance.now()),{capture:true});
    observe();
  },small);
  const rec=()=>page.evaluate(()=>({t:performance.now(),stats:{...document.getElementById('screen').dataset},data:window.samples,clicks:window.clicks}));
  const move=(x,y)=>page.mouse.move(box.x+x,box.y+y);
  const key=async k=>{await page.locator('#screen').press(k);await wait(530)};
  const click=async(x,y)=>{await move(x,y);await wait(100);await page.mouse.down();await wait(68);await page.mouse.up()};
  async function centerWindow(){
   for(let attempt=0;attempt<4;attempt++){
    const check=(await rec()).data.at(-1);
    if(!check||check.title<160||Math.abs(check.x)>(small?340:460))throw Error('unrecognized toolbar '+JSON.stringify(check));
    if(Math.abs(check.x)<=8)return;
    const coord=(small?660:680)+check.x;
    await move(coord,small?56:114);await wait(300);await page.mouse.down();await wait(185);
    try{
     await page.mouse.move(box.x+(small?660:680),box.y+(small?56:114),{steps:14});
     await wait(900);
    }finally{await page.mouse.up()}
    await wait(650);
   }
  }
  await centerWindow();
  if(mode==='center'){await shot('center');return}
  if(mode==='click'){
    await click(small?384:118,small?225:450);await wait(700);
    await click(small?384:118,small?225:450);await wait(600);
    for(let i=0;i<+rounds;i++){
      const which=i%2===0?'b':'a',y=which==='a'?450:518;
      await click(small?383:110,small?y/2:y);await wait(+seconds);
      const a=await rec(),t=a.clicks.at(-1);
      const before=a.data.filter(x=>x.t<t).at(-1);
      const after=a.data.find(x=>x.t>t && (which==='a'?x.b-x.a:x.a-x.b)>6);
      const delta=after && (which==='a'?before.a-before.b:before.b-before.a)>6 ? +(after.t-t).toFixed(2):null;
      out.rounds.push({i,t,which,before,after,delta});
      if(i<2)await shot('click'+i);
    }
    out.latency=stats(out.rounds.filter(x=>x.delta!==null).map(x=>x.delta));
    await key('Control+Shift+h');await wait(800);
  }else if(mode==='drag'){
    await click(small?660:685,small?56:113);await wait(850);
    await shot("before");
    for(let j=0;j<+rounds;j++){
      const center=small?660:685,dy=small?56:114,amplitude=234;
      await centerWindow();const check=(await rec()).data.at(-1);
      if(check.title<160||Math.abs(check.x)>55)throw Error('window not centered: '+JSON.stringify(check));
      await move(center,dy);await wait(200);
      await page.mouse.down();await wait(220);
      const start=await status(),init=(await rec()).stats;
      const t0=await page.evaluate(()=>performance.now());
      let sent=0;
      try{
        const ts=performance.now();
        while(true){
          const t=(performance.now()-ts)/1000;
          if(t>=+seconds)break;
          const dx=Math.round(amplitude*Math.sin(t*Math.PI));
          await move(center+dx,dy);
          sent++;
          const due=ts+sent*1000/60-performance.now();
          if(due>0)await wait(due);
        }
        await move(center,dy);
      }catch(e){await page.mouse.up();throw e}
      const end=await rec(),finish=await status();await wait(660);await page.mouse.up();
      await wait(1150);
      const frames=end.data.filter(x=>x.t>=t0&&x.t<=end.t);
      const intervals=frames.slice(1).map((x,i)=>x.t-frames[i].t);
      const changes=frames.filter((f,i)=>i&&f.x!==frames[i-1].x);
      const xs=frames.map(f=>f.x);
      const ms=end.t-t0;
      const rr={j,sent,init,final:end.stats,begin:t0,ms,fps:+(frames.length*1000/ms).toFixed(2),motionFPS:+(changes.length*1000/ms).toFixed(2),range:[Math.min(...xs),Math.max(...xs)],count:frames.length,serverSeq:[start.frames,finish.frames],startGPU:start.scanout,endGPU:finish.scanout,ifms:stats(intervals),frames};
      out.rounds.push(rr);const {frames:_,startGPU:_s,endGPU:_e,init:_i,final:_f,...short}=rr;console.log(short);
      if(changes.length<3){await shot('failed');throw Error('no window motion')}
    }
    await centerWindow();out.ifms=stats(out.rounds.flatMap(r=>r.frames.slice(1).map((x,i)=>x.t-r.frames[i].t)));
    out.fps=out.rounds.reduce((s,r)=>s+r.count,0)*1000/out.rounds.reduce((s,r)=>s+r.ms,0);
    out.motionFPS=out.rounds.reduce((s,r)=>s+r.motionFPS,0)/out.rounds.length;
  }else throw Error('mode');
  await shot("after");out.end=await status();
  console.log({fps:out.fps,motion:out.motionFPS,interval:out.ifms,latency:out.latency,errors:out.errors.length});
 }catch(e){out.errors.push(e.message);throw e}
 finally{
  out.endUTC=new Date().toISOString();fs.writeFileSync(path.join(dir,label+'.json'),JSON.stringify(out,null,2));await b.close();
 }
})().catch(e=>{console.error(e.message);process.exitCode=1});
