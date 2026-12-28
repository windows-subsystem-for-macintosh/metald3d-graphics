# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import json,hashlib,collections
logs=Path(__file__).resolve().parents[4]/'wsm-logs'
for n in range(15,21):
 for run in sorted(logs.glob(f'wsm-g3-v{n}-*')):
  if not (run/'status.json').is_file(): continue
  status=json.loads((run/'status.json').read_bytes())
  print(run.name,status['exit'],status['phase'])
  if status['phase']!='captured':continue
  assert status['stopped'] and status['after_verified']
  panel=run/'panel'
  m=json.loads((panel/'summary.json').read_bytes())
  rows=list(map(json.loads,(panel/'events.jsonl').read_bytes().splitlines()))
  new=[r for r in rows if 'frame' in r]
  count=collections.Counter(r['result'] for r in new)
  print(status['login_returns'],'returns',len(new),'sampled',count,'last counter',rows[-1].get('panel',{}).get('frames'))
  if not new:continue
  first=m['first']
  pair=m['pair']
  for key in ['first','a','b','latest']:
   p=panel/(key+'.jpg')
   if not p.exists():continue
   record=first if key=='first' else new[-1] if key=='latest' else pair[key]
   assert hashlib.sha256(p.read_bytes()).hexdigest()==record['sha256']
   assert any(r['frame']==record['frame'] and r['sha256']==record['sha256'] for r in new)
   print(key,record['frame'],record['elapsed_ms'],record['sha256'])
  if first:
   post=[r for r in new if r['elapsed_ms']>=first['elapsed_ms']]
   print('post-first',len(post),'blank_or_low_contrast',sum(r['result']=='blank_or_low_contrast' for r in post))
