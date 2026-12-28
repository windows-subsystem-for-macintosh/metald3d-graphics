// SPDX-License-Identifier: GPL-3.0-or-later
// Reposition the isolated test Calculator after session restore, before measurement only.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{chromium}=require('playwright');
const id=process.env.WSM_RUN;
assert(/^wsm-g3-v25-\d{8}-\d{6}-[0-9a-f]{6}$/.test(id));
const out=path.resolve(__dirname,'../../../wsm-logs',id,'browser');
fs.mkdirSync(out,{recursive:true});
(async()=>{
 const b=await chromium.launch({headless:true,...(fs.existsSync(chromium.executablePath())?{}:{channel:"msedge"})});
 try{
 const p=await b.newPage({viewport:{width:1440,height:940},deviceScaleFactor:1});
 await p.goto('http://127.0.0.1:18081/',{waitUntil:'domcontentloaded'});
 await p.waitForFunction(()=>document.querySelector('#veil').hidden&&Number(document.querySelector('#screen').dataset.frame)>0,undefined,{timeout:10000});
 const box=await p.locator('#screen').boundingBox();assert(box.width===1280&&box.height===800);
 const target=process.argv[2]==='home'?216:525;
 const track=()=>p.evaluate(()=>{
    const c=document.querySelector('#screen').getContext('2d');
    const d=c.getImageData(0,0,1280,800).data;let n=0,X=0,Y=0;
    for(let y=70;y<692;y++)for(let x=175;x<790;x++){
      const i=(y*1280+x)*4,j=i+23*4;
      if(d[i]>191&&d[i]-d[i+1]>69&&d[i+1]<124&&d[i+2]>43&&d[i+2]<157&&d[j]>190&&d[j+1]>133&&d[j+1]-d[j+2]>50&&
         d[i-60]<102&&d[i+4*122]<112&&d[i+4*59]<112) {n++;X+=x;Y+=y}
    }
    return {hits:n,x:Math.round(X/n),y:Math.round(Y/n)};
 });
 const s=await(await p.request.get('http://127.0.0.1:18081/api/status')).json();assert(s.aqua==='desktop'&&s.connected&&s.power);
 for(let i=0;i<4;i++){
    const a=await track();console.log('detected',a);
    assert(a.hits>32&&a.hits<200&&a.x>180&&a.x<720&&a.y>70&&a.y<690);
    if(Math.abs(a.x-target)<=5&&Math.abs(a.y-300)<=1){
      await p.screenshot({path:path.join(out,'restored-'+target+'.png')});return;
    }
    await p.mouse.move(box.x+a.x+137,box.y+a.y);await p.waitForTimeout(300);await p.mouse.down();
    try{await p.waitForTimeout(300);await p.mouse.move(box.x+target+137,box.y+300,{steps:28});await p.waitForTimeout(850)}
    finally{await p.mouse.up()}
    await p.waitForTimeout(1400)
 }
 throw Error('could not settle window')
 }finally{await b.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1})
