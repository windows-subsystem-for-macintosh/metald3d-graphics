/* SPDX-License-Identifier: GPL-3.0-or-later */
// Finite 10 minute end-to-end non-input check; records DOM state + local screen evidence.
const {chromium}=require('playwright'), fs=require('fs'), path=require('path'), assert=require('assert/strict');
const run=process.env.WSM_RUN;assert(/^wsm-g3-v25-\d{8}-\d{6}-[a-f0-9]{6}$/.test(run));
const root=path.resolve(__dirname,'../../../wsm-logs',run,'browser');
fs.mkdirSync(root,{recursive:true});
const log=path.join(root,'browser-samples.jsonl');
assert(!fs.existsSync(log));
(async()=>{
 const b=await chromium.launch({headless:true,...(fs.existsSync(chromium.executablePath())?{}:{channel:'msedge'})});
 const errors=[], samples=[];const counts={};
 try{
 const page=await b.newPage({viewport:{width:1440,height:940},deviceScaleFactor:1});
 page.on('pageerror',e=>errors.push(e.message));
 page.on('response',r=>{if(r.url().endsWith('/frame.jpg'))counts[r.status()]=(counts[r.status()]||0)+1});
 await page.goto('http://127.0.0.1:18081/',{waitUntil:'domcontentloaded'});
 await page.waitForFunction(()=>document.querySelector('#veil').hidden&&document.querySelector('#screen').dataset.frame>0,undefined,{timeout:60000});
 const start=performance.now();let snap=0;
 while(true){
  const row=await page.evaluate(()=>{
   const img=document.querySelector('#screen');
   return {visible:document.querySelector('#veil').hidden,w:img.width,h:img.height,
           patches:Number(img.dataset.patches),full:Number(img.dataset.full),frame:Number(img.dataset.frame),status:document.querySelector('#state').textContent};
  });
  row.ms=Math.round(performance.now()-start);
  row.utc=new Date().toISOString();
  samples.push(row);
  fs.appendFileSync(log,JSON.stringify(row)+'\n');
  if(row.ms>=snap*120000){
   console.log(row);
   await page.screenshot({path:path.join(root,'monitor-'+snap+'.png'),timeout:7000});snap++;
  }
  if(row.ms>=600000)break;
  await page.waitForTimeout(1000);
 }
 const ok=samples.filter(s=>s.visible&&s.w===1280&&s.h===800&&s.frame>0);
 const changes=samples.filter((s,i)=>i>0&&s.frame!==samples[i-1].frame);
 const snapshots=[samples[0],...changes,samples.at(-1)];
 const maxGap=items=>Math.max(...items.slice(1).map((s,i)=>s.ms-items[i].ms));
 const report={run,browser:b.version(),elapsed_ms:samples.at(-1).ms,total:samples.length,displayed:ok.length,updates:changes.length,counts,errors,
    start:samples[0],end:samples.at(-1),max_poll_gap_ms:maxGap(samples),max_unchanged_ms:maxGap(snapshots),
    regressions:changes.filter(s=>s.frame<samples[samples.indexOf(s)-1].frame).length};
 fs.writeFileSync(path.join(root,'browser-report.json'),JSON.stringify(report,null,2));
 console.log(report);assert.equal(samples.length,ok.length);assert.equal(errors.length,0);assert.equal(report.regressions,0);assert(changes.length>=6);
 }finally{await b.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1});
