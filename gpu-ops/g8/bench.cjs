/* SPDX-License-Identifier: GPL-3.0-or-later */
// Exactly one verified test VM. Requires a visually confirmed, aligned Finder or Safari page.
// Only scheduling changes within a run; collect CPU share and wall latency separately.
const fs=require('node:fs'),path=require('node:path'),assert=require("node:assert/strict");
const {execFileSync,spawn}=require('node:child_process');
const [kind,stem,order,modeA,modeB,duration="6",rounds="2"]=process.argv.slice(2),run=process.env.WSM_RUN;
const valid=['parallel','solo','wait','hybrid','wide','bin1','bin4'];
assert(valid.includes(modeA)&&valid.includes(modeB)&&['ab','ba','abba','baab','abbabaab','abbaabba'].includes(order));
assert(/^wsm-g3-v26-\d{8}-\d{6}-[0-9a-f]{6}$/.test(run)&&/^[a-z0-9-]{1,40}$/.test(stem));
assert(['drag','scroll','scene','calculator','click'].includes(kind)&&(+duration===4||+duration===6||+duration===8)&&['1','2'].includes(rounds));
assert(!process.env.WSM_HTML_TEST);
const base=path.resolve(__dirname,'../../wsm-logs',run);
const cases={
 drag:['../g4/bench.cjs','drag',duration,rounds],
 click:['../g4/bench.cjs','click','700','12'],
 scroll:['../g3/v26/scroll.cjs',duration,rounds],
 scene:['../g3/v26/scene.cjs'],
 calculator:['../g3/v26/calculator.cjs',duration,rounds]
};
const [script,...args]=cases[kind],log=path.join(base,stem+'-modes.jsonl');
const opt={cwd:__dirname,encoding:'utf8',env:{...process.env,WSM_DPI:'1'},windowsHide:true};
function control(v){
 const s=JSON.parse(execFileSync('wsl.exe',['-d','Ubuntu-24.04','--','python3','-B','mode.py',run,v],{...opt,timeout:35000}));
 assert.equal(s.run,run);return s;
}
function event(q){fs.appendFileSync(log,JSON.stringify(q)+'\n')}
function collect(name){
 const n=kind==='scene'?15:kind==='click'?13:Math.min(30,(+duration+2)*rounds+2)
 let raw="";
 const child=spawn("wsl.exe",["-d","Ubuntu-24.04","--","python3","-B","timing.py",run,name,String(n)],{...opt,stdio:['ignore','pipe','pipe'],timeout:58000});
 return new Promise((done,fail)=>{
   child.stdout.on('data',d=>raw+=d);child.stderr.on('data',d=>raw+=d);
   child.on('error',fail);child.on('close',code=>code?fail(Error(raw)):done(raw.trim()));
 });
}
(async()=>{
 fs.writeFileSync(log,'',{flag:'wx'});
 let last;
 try{
  for(const [j,g] of [...order].entries()){
    const current=g==='a'?modeA:modeB,label=stem+'-'+(j+1)+'-'+g;
    const before=control(current);
    if(last)assert.equal(before.adapter,last.adapter);
    const file=path.join(base,'bench',label+'.json');assert(!fs.existsSync(file));
    const shot=collect(label);
    let stdout;
    try{stdout=execFileSync(process.execPath,[script,label,...args],{...opt,timeout:62000})}
    finally{await shot}
    const after=control(current),f=JSON.parse(fs.readFileSync(file));
    assert.equal(after.before,before.tune);assert.equal(after.adapter,before.adapter);
    assert.equal(f.run,run);assert(!f.errors.length);
    const from=(kind==='drag'||kind==='click')?f.start:f.rounds[0].initial;
    const to=(kind==='drag'||kind==='click')?f.end:f.rounds.at(-1).final;
    assert(from.connected&&to.connected&&from.power&&to.power&&to.frames>from.frames);
    assert(to.metal.taken>from.metal.taken&&to.metal.errors===0&&to.metal.ticks>from.metal.ticks);
    if(to.scanout)assert(!to.scanout.errors);
    const v={kind,label,current,before,after,retired:to.metal.taken-from.metal.taken,submits:to.metal.submits-from.metal.submits,seq:[from.frames,to.frames],fps:f.fps,latency:f.latency,stdout};
    event(v);last=before;console.log(label,current,Math.round((f.fps||0)*100)/100,'FPS',v.retired,'hardware',f.latency||'');
  }
 }finally{event({restore:control('hybrid')})}
})().catch(e=>{console.error(e.message);process.exitCode=1});
