/* SPDX-License-Identifier: GPL-3.0-or-later */
// Verify the composited client against full-frame JPEGs with identical sequence numbers.
const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),assert=require('assert/strict');
const run=process.env.WSM_RUN;assert(/^wsm-g3-v26-\d{8}-\d{6}-[a-f0-9]{6}$/.test(run));
const root=path.resolve(__dirname,'../../../wsm-logs',run,'browser');
const url='http://127.0.0.1:18081/';
(async()=>{
 const b=await chromium.launch({headless:true,...(fs.existsSync(chromium.executablePath())?{}:{channel:'msedge'})});
 const records=[],errors=[];const local=!!process.env.WSM_HTML_TEST;
 try{
  const page=await b.newPage({viewport:{width:1440,height:940},deviceScaleFactor:1});
  page.on('pageerror',e=>errors.push(e.message));
  page.setDefaultTimeout(10000);
  if(local){
    const data=require('child_process').execFileSync(process.env.WSM_HTML_TEST,['-B','-c','import sys,viewer;sys.stdout.buffer.write(viewer.HTML.encode())']);
    await page.route(url,r=>r.fulfill({contentType:'text/html; charset=utf-8',body:data}));
  }
  await page.goto(url,{waitUntil:'domcontentloaded'});
  await page.waitForFunction(()=>document.querySelector('#veil').hidden&&document.querySelector('#screen').dataset.frame);
  const screen=page.locator('#screen');
  const box=await screen.boundingBox();
  const shot=async label=>{
    await page.waitForTimeout(950);
    const r=await page.evaluate(async()=>{
      const c=document.querySelector('#screen'),x=c.getContext('2d');
      const ref=document.createElement('canvas');ref.width=c.width;ref.height=c.height;
      const y=ref.getContext('2d',{alpha:false,willReadFrequently:true});
      for(let i=0;i<30;i++){
        const resp=await fetch('/frame.jpg',{cache:'no-store'});
        const seq=resp.headers.get('X-WSM-Frame');
        if(resp.headers.has('X-WSM-Rect'))throw Error('unexpected delta');
        const blob=await resp.blob(),bm=await createImageBitmap(blob);
        y.drawImage(bm,0,0);bm.close();
        if(seq!==c.dataset.frame){await new Promise(r=>setTimeout(r,70));continue}
        const a=x.getImageData(0,0,c.width,c.height).data, b=y.getImageData(0,0,c.width,c.height).data;
        let worst=0,any=0,over8=0,sum=0;
        for(let k=0;k<a.length;k+=4){
          let d=0;
          for(let q=0;q<3;q++){const v=Math.abs(a[k+q]-b[k+q]);d=Math.max(d,v);sum+=v;}
          if(d)any++;if(d>8)over8++;worst=Math.max(worst,d);
        }
        return {...c.dataset,any,over8,worst,mae:sum/(1280*800*3)};
      }
      throw Error('no matching frame');
    });
    console.log(label,r);records.push({label,...r});
    await page.screenshot({path:path.join(root,(local?'padded-':'')+label+'.png')});
  };
  await shot('adreno-home');
  const click=(x,y,button='left')=>page.mouse.click(box.x+x,box.y+y,{button,delay:100});
  await click(537,128,'right');await shot('adreno-menu');
  await screen.press('Escape');await page.waitForTimeout(700);
  await click(376,224);await shot('adreno-sidebar');
  await screen.press('Control+Shift+g');await page.waitForTimeout(1200);
  await page.keyboard.type('wsm27',{delay:145});await shot('adreno-keys');
  await screen.press('Escape');await page.waitForTimeout(700);await screen.press('Control+Shift+h');await shot('adreno-return');
  const fallback=await page.evaluate(async()=>{
      const r=await fetch('/frame.jpg',{headers:{'X-WSM-After':'1','X-WSM-Patch':'1'}});
      const bm=await createImageBitmap(await r.blob());
      return [r.status,bm.width,bm.height,r.headers.get('X-WSM-Rect')];
  });
  assert.deepEqual(fallback,[200,1280,800,null]);assert(+records.at(-1).patches>1);
  assert(records.every(r=>r.mae<.2&&r.over8<1500));assert.equal(errors.length,0);
 }finally{
  fs.writeFileSync(path.join(root,(local?'padded-':'')+'delta-check.json'),JSON.stringify({local,records,errors},null,2));
  await b.close();
 }
})().catch(e=>{console.error(e.message);process.exitCode=1});
