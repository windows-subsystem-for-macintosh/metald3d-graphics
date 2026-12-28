const {chromium}=require('playwright'),fs=require('fs'),assert=require('assert/strict');
const dir='../../../wsm-logs/'+process.env.WSM_RUN+'/browser/';fs.mkdirSync(dir,{recursive:true});
(async()=>{
const b=await chromium.launch({headless:true,...(fs.existsSync(chromium.executablePath())?{}:{channel:'msedge'})});
try{
const page=await b.newPage({viewport:{width:1440,height:940}});
const events=[],errors=[];
page.on('pageerror',e=>errors.push(e.message));
page.on('response',r=>{if(r.url().endsWith('/frame.jpg')||r.url().endsWith('/api/hid'))events.push([r.url().split('/').pop(),r.status()])});
await page.goto('http://127.0.0.1:18081/',{waitUntil:'domcontentloaded'});
const state=()=>page.evaluate(()=>({veil:!document.querySelector('#veil').hidden,phase:document.querySelector('#phase').textContent,n:document.querySelector('#screen').dataset.frame?1280:0,seq:document.querySelector('#screen').dataset.frame}));
await page.waitForTimeout(1000);
const first=await state();
console.log('initial',first);
await page.screenshot({path:dir+'starting.png'});
await page.waitForFunction(()=>document.querySelector('#veil').hidden&&document.querySelector('#screen').dataset.frame>0,undefined,{timeout:160000});
await page.waitForTimeout(3500);
const after=await state();
await page.screenshot({path:dir+'automatic.png'});
const result={first,after,events,errors};
fs.writeFileSync(dir+'automatic.json',JSON.stringify(result,null,2));
console.log(result);assert.equal(errors.length,0);assert(!events.some(v=>v[0]==='hid'));
}finally{await b.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1});
