/* SPDX-License-Identifier: GPL-3.0-or-later */
// Run from Windows, after visually confirming the selected workload in the isolated guest.
// A = the same queue without the plugin. B = the exact shipped balanced adaptive plugin.
const {execFileSync}=require('node:child_process');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const [kind,stem,order]=process.argv.slice(2), run=process.env.WSM_RUN;
assert(/^wsm-g3-v25-\d{8}-\d{6}-[a-f0-9]{6}$/.test(run));
assert(/^[a-z0-9-]{1,38}$/.test(stem));
assert(['drag','scroll','scene','click','calculator'].includes(kind));
const warmup=order==='a'&&stem.startsWith('warmup-');
assert(warmup||['abba','baab','abbabaab','abbaabba'].includes(order));
assert(!process.env.WSM_HTML_TEST);
const base=path.resolve(__dirname,'../../../wsm-logs',run), dir=path.join(base,'bench');
assert(fs.existsSync(base));fs.mkdirSync(dir,{recursive:true});
const output=path.join(base,stem+'-control.jsonl');
fs.writeFileSync(output,'',{flag:'wx'});
function control(action){
 const s=JSON.parse(execFileSync('wsl.exe',['-d','Ubuntu-24.04','--','python3','-B','switch_release.py',run,action],
   {encoding:'utf8',cwd:__dirname,timeout:30000}));
 assert.equal(s.run,run);assert(!s.counters.errors);
 if(action!=='read')assert.equal(s.revision,Number(action==='b'));
 return s;
}
function record(row){fs.appendFileSync(output,JSON.stringify(row)+'\n')}
const cases={
 drag:['../../g4/bench.cjs','drag','6','2'],
 click:['../../g4/bench.cjs','click','700','10'],
 scroll:['scroll.cjs','6','2'],
 calculator:['calculator.cjs','6','2'],
 scene:['scene.cjs']
};
const [script,...args]=cases[kind];
const childEnv={...process.env,WSM_DPI:'1'};
let activated=false;
try{
 for(const [i,group] of [...order].entries()){
  const label=stem+'-'+(i+1)+'-'+group, file=path.join(dir,label+'.json');
  assert(!fs.existsSync(file));activated=true;
  const before=control(group);
  if(stem.startsWith('quiet-'))assert(before.shape&&before.shape[0]>=179712,'Shape sampling is not yet quiescent');
  const stdout=execFileSync(process.execPath,[script,label,...args],{encoding:'utf8',cwd:__dirname,env:childEnv,timeout:68000});
  const after=control('read'), result=JSON.parse(fs.readFileSync(file));
  const draws=after.counters.taken-before.counters.taken;
  const reused=after.counters.memo-before.counters.memo;
  const submissions=after.counters.submits-before.counters.submits;
  record({group,label,kind,before,after,draws,reused,submissions,stdout});
  if(stem.startsWith('quiet-'))assert.deepEqual(before.shape,after.shape,'Unexpected diagnostic recording');
  assert.equal(after.revision,before.revision);
  assert.equal(result.run,run);assert.equal(result.errors.length,0);
  if(group==='a')assert.deepEqual(after.counters,before.counters);
  else {assert(draws>0&&submissions>0&&reused>=0)}
  const points=kind==='drag'||kind==='click'?[result.start,result.end]:result.rounds.flatMap(r=>[r.initial,r.final]);
  for(const p of points){
    assert(p.power&&p.connected&&p.aqua==='desktop');
    if(group==='a')assert.equal(p.metal,null);
    else assert(p.metal.mode==='adaptive'&&p.metal.revision===1&&p.metal.errors===0);
  }
  if(kind==='click')assert.equal(result.latency.n,10);
  console.log(label,'draws',draws,'memo',reused,'submits',submissions,'visible',result.fps?.toFixed(2)??result.latency);
 }
}finally{
 if(activated)record({restore:control('b')});
}
