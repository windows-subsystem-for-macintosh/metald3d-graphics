# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only counts; counts describe newly sampled JPEGs, not the whole display."""
import json,hashlib,collections
from pathlib import Path
root=Path(__file__).resolve().parents[4]/'wsm-logs'
for version in (18,19,20):
 for run in sorted(root.glob(f"wsm-g3-v{version}-*")):
  if not (run/'panel/events.jsonl').exists():continue
  panel=run/'panel'
  rows=[json.loads(l) for l in (panel/'events.jsonl').read_bytes().splitlines()]
  data=[x for x in rows if 'frame' in x]
  status=json.loads((run/'status.json').read_bytes())
  assert status['stopped'] and status['after_verified']
  print(run.name,'IDFB frame counter',rows[-1]['panel']['frames'],'decoded JPEG samples',len(data))
  black=hashlib.sha256(next(root.glob("wsm-g3-v18-*/panel/latest.jpg")).read_bytes()).hexdigest()
  for label,subset in [('all',data),('counter >= 7',[x for x in data if x['frame']>=7]),('last 30s',[x for x in data if x['elapsed_ms']>=rows[-1]['elapsed_ms']-30000])]:
   cnt=collections.Counter()
   for x in subset:
    kind='black' if x['sha256']==black else ('low-contrast' if x['result']=='blank_or_low_contrast' else 'visible')
    cnt[('odd' if x['frame']%2 else 'even')+' '+kind]+=1
   print(label,len(subset),dict(cnt))
