# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import json,collections,statistics,sys
root=Path(__file__).resolve().parents[2]/'wsm-logs'
def parse(p):
 tag=p.stem
 a=json.loads(p.read_bytes())
 if a.get('mode')!='drag' or 'fps' not in a or a.get('errors'):return
 rr=a['rounds']
 result=dict(run=p.parents[1].name,label=tag,small=a.get('small',False),fps=round(a['fps'],3),motion=round(a['motionFPS'],3),p50=a['ifms']['p50'],p95=a['ifms']['p95'],serverFPS=round(sum((r['serverSeq'][1]-r['serverSeq'][0]) for r in rr)/sum(r['ms'] for r in rr)*1000,3),frames=sum(r['count'] for r in rr),spans=[r['range'] for r in rr])
 c=collections.defaultdict(list)
 f=p.parent/(tag+'-engines.csv')
 if f.exists():
  for line in f.read_text().splitlines():
   t,ident,n=line.strip().split(',');c[ident].append(int(n))
  result['engines']=sorted([(round((max(v)-min(v))/1e7,5),k) for k,v in c.items()],reverse=True)[:2]
 f=p.parent/(tag+'-perf.jsonl')
 if f.exists():
  d=list(map(json.loads,f.read_bytes().splitlines()))
  sel=[]
  for r in rr:
   start,end=r['serverSeq']
   matches=[row for row in d if start<=row.get('panel',{}).get('frames',-1)<=end]
   if len(matches)>3:sel.append((matches[1],matches[-2]))
  duration=sum(y['mono']-x['mono'] for x,y in sel)
  if duration:
   result['total_cores']=round(sum(y['total_us']-x['total_us'] for x,y in sel)/duration/1e6,3)
   result['peakMB']=round(max(row['mem'] for row in d)/1048576)
   def cores(k):return round(sum(y['cpu'].get(k,0)-x['cpu'].get(k,0) for x,y in sel)/duration,3)
   result['cores']={k:cores(k) for k in d[0]['cpu'] if cores(k)>.01}
   result['measured_s']=round(duration,3)
 if rr[0].get('endGPU'):
  def delta(k):return sum(r['endGPU'][k]-r['startGPU'][k] for r in rr)
  result['gpu']={k:delta(k) for k in ('calls','published','submits','errors')}
  result['gpu'].update({k:round(delta(k)/max(1,delta('published' if k=='encode_ms' else 'calls')),3) for k in ('gpu_ms','dispatch_ms','encode_ms','recv_ms')})
 return result
if __name__=='__main__':
 for p in sorted(root.glob('wsm-g3-v2*/bench/*.json')):
  if sys.argv[1:] and p.stem not in sys.argv[1:]:continue
  a=json.loads(p.read_bytes())
  if a.get('mode')=='click':
   print(p.stem,a.get('latency'))
  elif (res:=parse(p)):print(res)
