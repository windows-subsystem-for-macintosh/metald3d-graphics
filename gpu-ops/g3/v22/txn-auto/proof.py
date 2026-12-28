# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the end-to-end display evidence and link only the non-sensitive Finder samples."""
from pathlib import Path
import json,hashlib,sys,re
root=Path(__file__).resolve().parents[1]
logs=root.parents[2]/'wsm-logs'
sys.path.insert(0,str(root))
from verify_display import check
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def rows(p):return list(map(json.loads,p.read_bytes().splitlines()))
def save(p,x):
 p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
 assert load(p)==json.loads(json.dumps(x))
a=logs/'wsm-g3-v21-20261227-003626-9541b9'
b=logs/'wsm-g3-v22-20261227-005511-105d23'
c=logs/'wsm-g3-v22-20261227-010202-b8e393'
browser=c/'browser'
shot=c/'checks'
auto=load(browser/'automatic.json')
assert auto['first']['veil'] and auto['first']['n']==0
assert not auto['after']['veil'] and auto['after']['n']==1280 and not auto['errors']
assert not any(name=='hid' for name,code in auto['events'])
names='steady-idle left key-dialog key-text mouse-menu list-after icons-after compact-click compact-full after-ten-minutes end-home'.split()
for name in names:
 data=load(browser/(name+'.json'))
 assert data['label']==name and not data['errors'] and data['before']['aqua']==data['after']['aqua']=='desktop'
 assert not data['operations'] or (data['actions'] and all(s==204 for s in data['actions']))
 assert (browser/(name+'.png')).read_bytes().startswith(b'\x89PNG')
assert load(browser/'key-text.json')['actions']==[204]*5
assert load(browser/'steady-idle.json')['before']['frames']==load(browser/'steady-idle.json')['after']['frames']
for res in load(browser/'viewport-test.json')['results']:
 r=res['rect']
 assert all((r['x']>=-.1,r['y']>=-.1,r['x']+r['width']<=res['width']+.1,r['y']+r['height']<=res['height']+.1,abs(r['width']/r['height']-1.6)<.001))
assert not load(browser/'viewport-test.json')['errors']
if '--before-stop' in sys.argv:
 print('Auto handoff, new/idle frames, keyboard, mouse, viewport: verified');sys.exit()
va,vb,vc=check(a,641),check(b),check(c)
for d,res in [(a,va),(b,vb),(c,vc)]:
 save(d/'continuity.json',res)
 assert res['exit']==0 and res['bad_polls']==0
assert va['continuous_10min'] and vc['continuous_10min']
for res in (vb,vc):
 assert res['gate']['attempts']==1 and res['gate']['phase']=='desktop'
 assert [k['phase'] for k in res['gate']['history']]==['waiting','submitted','desktop']
sample=rows(browser/'browser-samples.jsonl')
report=load(browser/'browser-report.json')
assert sample[-1]['ms']>=600000 and report['elapsed_ms']==sample[-1]['ms']
assert report['total']==len(sample)==report['displayed'] and report['errors']==[]
assert not report['regressions'] and not any(r['frame']>s['frame'] for r,s in zip(sample,sample[1:]))
assert all(s['visible'] and s['w']==1280 and s['h']==800 and s['frame']>0 for s in sample)
assert sample[-1]['frame']>sample[0]['frame'] and report['updates']>=6
assert (c/'panel/desktop.jpg').is_file()
for i in range(6):
 assert (browser/('monitor-%d.png'%i)).read_bytes().startswith(b'\x89PNG')
state=load(c/'status.json')
assert state['login_attempts']==1 and state['desktop'] and state['stopped'] and state['after_verified']
proof={}
for d in (a,b,c):
 for f in sorted(d.rglob('*')):
  if f.is_file() and f.name!='proof-hashes.json':
   proof[str(f.relative_to(logs))]=sha(f)
save(c/'proof-hashes.json',proof)
for name,h in load(c/'proof-hashes.json').items():assert sha(logs/name)==h
print('Files checked:',len(proof))
print('v21 / v22.1 / v22.2 desktop seconds:',va['seconds'],vb['seconds'],vc['seconds'])
print('Browser',report['elapsed_ms'],report['displayed'],report['updates'],report['max_unchanged_ms'])
print('Desktop',vc['polls'],vc['fresh_samples'],vc['bad_polls'],vc['process_samples'])
print('PID continuity',vc['process_ids'])
