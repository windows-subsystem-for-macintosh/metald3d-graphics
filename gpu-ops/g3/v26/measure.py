#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""End-to-end block comparison. Require both control and hardware either side of the crossover."""
import json,math,sys,hashlib,re,statistics
from pathlib import Path
def percentile(values,p):
    return round(sorted(values)[math.ceil(len(values)*p)-1],2) if values else None
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
def samples(filename):
    data=load(filename)
    assert not data['errors'],filename
    assert data['run']==filename.parents[1].name and filename.stem==data['label']
    assert data['mode'] in ('drag','scroll','scene','calculator')
    records=[]
    for r in data['rounds']:
        if data['mode']=='drag':
            assert data['small']
            count=r['count']
            changed=round(r['motionFPS']*r['ms']/1000)
            assert r['range'][0]<-125 and r['range'][1]>125
            gaps=[b['t']-a['t'] for a,b in zip(r['frames'],r['frames'][1:])]
        else:
            count=r['frames']
            changed=r['motion']
            gaps=r['intervals']
            if data['mode']=='scroll':assert r['sent']>=int(r['ms']*0.022)
            if data['mode']=='calculator':
                valid=[s for s in r['samples'] if s['x'] is not None]
                moves=[s for i,s in enumerate(valid) if i and abs(s['x']-valid[i-1]['x'])>1]
                assert len(moves)==changed and count==len(r['samples']) and len(valid)>=.96*count
                assert min(s['x'] for s in valid)<r['base']-119 and max(s['x'] for s in valid)>r['base']+119
                assert gaps==[b['t']-a['t'] for a,b in zip(moves,moves[1:])]
        assert 0<changed<=count and r['ms']>=2500 and len(gaps)>5
        records.append((count,changed,r['ms'],gaps))
    return data,records
def summarize(records):
    count=sum(v[0] for v in records);motion=sum(v[1] for v in records)
    elapsed=sum(v[2] for v in records)
    gaps=[g for row in records for g in row[3]]
    return dict(rounds=len(records),frames=count,motion=motion,seconds=round(elapsed/1000,3),
                fps=round(1000*count/elapsed,4),motion_fps=round(1000*motion/elapsed,4),
                gaps=len(gaps),p50_ms=percentile(gaps,.5),p95_ms=percentile(gaps,.95),
                max_ms=percentile(gaps,1))
def compare(base,stem,order="abba"):
    assert order in ('abba','baab','abbaabba','abbabaab')
    totals={'a':[],'b':[]};blocks=[];browser=set();mode=set()
    for j,group in enumerate(order,1):
        f=base/'bench'/f'{stem}-{j}-{group}.json'
        data,records=samples(f)
        browser.add(data['browser']);mode.add(data['mode'])
        totals[group].extend(records)
        blocks.append(dict(input=f.name,sha256=sha(f),group=group,**summarize(records)))
    assert len(browser)==len(mode)==1 and len(totals['a'])==len(totals['b'])
    a,b=map(summarize,totals.values())
    fps='motion_fps' if 'drag' not in mode else 'fps'
    return dict(run=base.name,order=order,browser=browser.pop(),mode=mode.pop(),metric=fps,blocks=blocks,control=a,hardware=b,
                fps_gain_pct=round(100*(b[fps]/a[fps]-1),2),
                motion_gain_pct=round(100*(b['motion_fps']/a['motion_fps']-1),2),
                p95_drop_pct=round(100*(1-b['p95_ms']/a['p95_ms']),2),
                definition=('Window-motion samples from the observed Calculator titlebar; resets excluded.' if 'calculator' in mode else 'Actual browser-observed Finder frames, or materially changed Safari stripe samples. Gaps exclude resets, each trial starts separately. Not a confidence interval.'))
if __name__=='__main__':
    rid,stem=sys.argv[1:3]
    assert re.fullmatch('wsm-g3-v26-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}',rid) and re.fullmatch('[a-z0-9-]+',stem)
    root=Path(__file__).resolve().parents[3]/'wsm-logs'/rid
    result=compare(root,stem,*(sys.argv[3:]))
    out=root/(stem+'-result.json')
    blob=json.dumps(result,indent=2)+'\n'
    if out.exists(): assert out.read_text()==blob
    else:out.write_text(blob)
    print(json.dumps({k:v for k,v in result.items() if k not in ('blocks','definition')}))
