/* SPDX-License-Identifier: GPL-3.0-or-later */
// Load only the HTML from the working copy. No mocked panel, frame or control responses.
const {chromium}=require('playwright');
const fs=require('fs'),path=require('path'),assert=require('assert/strict'),cp=require('node:child_process');
const run=process.env.WSM_RUN;assert(/^wsm-g3-v22-\d{8}-\d{6}-[0-9a-f]{6}$/.test(run));
const root=path.resolve(__dirname,'../../../wsm-logs',run,'browser');
const url='http://127.0.0.1:18081/';
const source=cp.execFileSync(process.env.WSM_TEST_PYTHON,['-B','-c','import viewer,sys;sys.stdout.buffer.write(viewer.HTML.encode())']);
(async()=>{
 const browser=await chromium.launch({headless:true,...(fs.existsSync(chromium.executablePath())?{}:{channel:'msedge'})});
 try{
  const page=await browser.newPage({viewport:{width:1280,height:720}});
  const errors=[],results=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.route(url,r=>r.fulfill({contentType:'text/html; charset=utf-8',body:source}));
  await page.goto(url,{waitUntil:'domcontentloaded'});
  await page.waitForFunction(()=>document.querySelector('#veil').hidden&&document.querySelector('img').naturalWidth===1280,undefined,{timeout:12000});
  await page.getByText('全屏',{exact:true}).click();
  await page.waitForFunction(()=>!!document.fullscreenElement);
  for(const [width,height] of [[1280,720],[1366,768],[960,645],[800,1100]]){
   await page.setViewportSize({width,height});await page.waitForTimeout(300);
   const rect=await page.locator('#screen').boundingBox();
   results.push({width,height,rect});
   assert(rect.x>=-.1&&rect.y>=-.1&&rect.x+rect.width<=width+.1&&rect.y+rect.height<=height+.1);
   assert(Math.abs(rect.width/rect.height-1.6)<0.001);
   if(width===1280)await page.screenshot({path:path.join(root,'full-presentation.png')});
  }
  assert(!errors.length);console.log(results);
  fs.writeFileSync(path.join(root,'viewport-test.json'),JSON.stringify({source:'working copy HTML against live v22 panel',results,errors},null,2));
 }finally{await browser.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1});
