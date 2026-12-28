/* SPDX-License-Identifier: GPL-3.0-or-later */
// Use only this repository's isolated developer panel. Fresh headless browser, no saved profile.
const {chromium}=require("playwright");
const fs=require("node:fs");
const path=require("node:path");
const assert=require("node:assert/strict");
const run=process.env.WSM_RUN;
assert(/^wsm-g3-v26-\d{8}-\d{6}-[a-f0-9]{6}$/.test(run));
const dir=path.resolve(__dirname,'../../../wsm-logs',run,'browser');
fs.mkdirSync(dir,{recursive:true});
const url='http://127.0.0.1:18081/';
const label=process.argv[2];
assert(/^[a-z0-9-]+$/.test(label));
const capture=path.join(dir,label+'.png');
assert(!fs.existsSync(capture));
(async()=>{
 const opts=fs.existsSync(chromium.executablePath())?{}:{channel:'msedge'};
 const browser=await chromium.launch({headless:true,...opts});
 try{
  const ctx=await browser.newContext({viewport:process.env.WSM_COMPACT?{width:960,height:645}:{width:1440,height:940},deviceScaleFactor:1});
  const page=await ctx.newPage();
  page.setDefaultTimeout(12000);
  const errors=[],actions=[];
  page.on('pageerror',err=>errors.push(err.message));
  page.on('response',r=>{if(r.url()===url+'api/hid')actions.push(r.status())});
  await page.goto(url,{waitUntil:'domcontentloaded'});
  assert.equal(await page.title(),'WSM · Finder');
  await page.waitForFunction(()=>document.querySelector('#veil').hidden&&document.querySelector('#screen').dataset.frame>0);
  let box=await page.locator('#screen').boundingBox();
  const status=async()=>await (await ctx.request.get(url+'api/status')).json();
  const before=await status();assert.equal(before.aqua,'desktop');
  assert(before.connected&&before.power);
  const click=async(x,y,button)=>{await page.mouse.click(box.x+box.width*x/1280,box.y+box.height*y/800,{button,delay:100})};
  for(const op of process.argv.slice(3)){
   if(op==='full'){await page.getByText('全屏',{exact:true}).click();await page.waitForFunction(()=>!!document.fullscreenElement)}else if(op==='home') await page.locator('#screen').press('Control+Shift+h');
   else if(op==='goto')await page.getByText('前往文件夹').click();
   else if(op==='probe'){await page.locator('#screen').focus();await page.keyboard.type('wsm27',{delay:140})}
   else if(op==='keys')await page.locator('#screen').press('Control+Shift+g');
   else if(op==='esc')await page.getByText('Esc',{exact:true}).click();
   else if(op==='new')await page.getByText('新建窗口').click();
   else if(op==='list')await page.locator('#screen').press('Control+2');
   else if(op==='icons')await page.locator('#screen').press('Control+1');
   else if(op==='desktop')await click(110,450,'left');
   else if(op==='context')await click(454,255,'right');
   else if(op==='safari')await click(490,750,'left');
   else if(op==='calc-test'){
     const screen=page.locator('#screen');
     for(const key of ['Escape','1','2','3','Shift+Equal','7','7','Enter']){
       await screen.press(key);await page.waitForTimeout(230);
     }
   }
   else if(op==='calculator')await click(694,750,'left');
   else if(op==='newtab')await page.locator('#screen').press('Control+t');
   else if(op==="reload")await page.locator("#screen").press("Control+r");
   else if(op==='quit')await page.locator('#screen').press('Control+q');
   else if(op==='lab'||op==='gl'||op==='scene'){
     const screen=page.locator('#screen');
     await screen.press('Control+l');
     await page.waitForTimeout(450);
     for (const ch of (op==='scene'?'http://127.0.0.1:8789/':op==='gl'?'http://127.0.0.1:8788/':'http://127.0.0.1:8787/')) {
       await screen.press(ch===':'?'Shift+Semicolon':ch);
       await page.waitForTimeout(85)
     }
     await page.waitForTimeout(250);
     await screen.press('Enter');
     await page.waitForTimeout(2500);
   }
   else if(op==='top')await page.locator('#screen').press('Home');
   else if(op==='page')await page.locator('#screen').press('PageDown');
   else if(op==='close')await page.locator('#screen').press('Control+w');
   else throw Error('Invalid check');
   await page.waitForTimeout(1100);box=await page.locator('#screen').boundingBox();
  }
  const after=await status();assert(after.connected&&after.power);
  await page.screenshot({path:capture,timeout:8000});
  const result={label,at:new Date().toISOString(),box,operations:process.argv.slice(3),before,after,actions,errors};
  fs.writeFileSync(path.join(dir,label+'.json'),JSON.stringify(result,null,2));
  console.log(JSON.stringify(result));
  assert.deepEqual(errors,[]);
  assert(actions.every(code=>code===204));
  if(process.argv.length>3)assert(actions.length>0);
 }finally{await browser.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1});


