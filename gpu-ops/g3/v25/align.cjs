/* SPDX-License-Identifier: GPL-3.0-or-later */
// Apply a measured window adjustment on the isolated 1280x800 test panel.
const {chromium}=require("playwright"),assert=require("node:assert/strict");
const coords=process.argv.slice(2).map(Number);
assert(/^wsm-g3-v25-\d{8}-\d{6}-[0-9a-f]{6}$/.test(process.env.WSM_RUN));
assert(coords.length>0&&coords.length%4===0&&coords.every((v,i)=>Number.isInteger(v)&&v>=0&&v<(i%2?800:1280)));
(async()=>{
 let b=await chromium.launch({headless:true,...fsExists(chromium.executablePath())?{}:{channel:"msedge"}});
 try{
  let page=await b.newPage({viewport:{width:1440,height:940}});
  await page.goto('http://127.0.0.1:18081/');
  await page.waitForFunction(()=>document.querySelector('#veil').hidden&&document.querySelector('#screen').dataset.frame>0);
  let box=await page.locator('#screen').boundingBox();assert.equal(box.width,1280);assert.equal(box.height,800);
  const move=(x,y,steps=1)=>page.mouse.move(box.x+x,box.y+y,{steps});
  for(let n=0;n<coords.length;n+=4){
   let [x,y,u,v]=coords.slice(n,n+4);await move(x,y);await page.waitForTimeout(450);
   await page.mouse.down();
   try{await page.waitForTimeout(260);
    for(let i=1;i<=18;i++){await move(Math.round(x+(u-x)*i/18),Math.round(y+(v-y)*i/18));await page.waitForTimeout(60);}
    await page.waitForTimeout(380);
   }finally{await page.mouse.up();}
   await page.waitForTimeout(1100)
  }
  console.log(await page.locator('#screen').getAttribute('data-frame'));
 }finally{await b.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1});
function fsExists(p){return require("fs").existsSync(p);}
