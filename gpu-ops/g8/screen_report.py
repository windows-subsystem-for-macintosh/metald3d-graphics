#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare like-for-like content changes at the raw input, not headless-loop callbacks."""
from pathlib import Path
import json,sys,statistics,collections
from summarize import ROOT,measure,read,sha
def stats(arr):
    return dict(count=len(arr),p50_ms=measure.percentile(arr,.5),p95_ms=measure.percentile(arr,.95))

def compute(folder,kind,order='abbabaab'):
    source=folder/'panel/screen-cost.jsonl'
    lines=[json.loads(x) for x in source.read_bytes().splitlines()]
    files={str(source.relative_to(folder)):sha(source)}
    totals=collections.defaultdict(collections.Counter)
    gaps={'web':[],'raw':[]}
    latencies=collections.defaultdict(list)
    by_section=[]
    for i,group in enumerate(order,1):
        tag='screen-'+kind+'-'+str(i)+'-'+group
        path=folder/'display'/(tag+'.json')
        x=read(path)
        files[str(path.relative_to(folder))]=sha(path)
        key=x['mode'];cfg=x['cfg']
        assert key==('web' if group=='a' else 'raw')==cfg['mode']
        assert x['run']==folder.name and x['kind']==kind==cfg['kind'] and not x['errors']
        assert x['name']==cfg['name']==tag and x['high']['metal']['taken']>x['left']['metal']['taken']
        assert x['end']['frames']>x['left']['frames'] and not x['end']['scanout']['errors']
        assert x['sent']>=x['rate']*5.9
        assert cfg['end_ns']-cfg['start_ns']==6400000000
        before,after=x['prior'][0],x['post'][0]
        assert min(before['rtt'],after['rtt'])<70
        offset=(before['delta']+after['delta'])/2
        # Use the same fixed 5.5-second interior in both modes. In particular,
        # never count initial and final full-frame refreshes as user motion.
        t0=cfg['start_ns']+350000000
        t1=cfg['start_ns']+5850000000
        trial=[v for v in lines if v['name']==tag]
        assert all(t['mode']==key and t['kind']==kind and cfg['start_ns']<=t['ns']<cfg['end_ns'] for t in trial)
        assert all(a['serial']<b['serial'] and a['ns']<b['ns'] for a,b in zip(trial,trial[1:]))
        assert len(trial)>12
        if kind=='drag':
            assert all(0<=z['value']<=624 for z in trial),[z['value'] for z in trial if z['value']<0]
            assert min(v['value'] for v in trial)<200 and max(v['value'] for v in trial)>430
        samples=[r for r in trial if t0<=r['ns']<t1]
        moved=[b for a,b in zip(trial,trial[1:]) if a['value']!=b['value'] and t0<=b['ns']<t1]
        assert len(moved)>=10
        intervals=[(b['ns']-a['ns'])/1e6 for a,b in zip(moved,moved[1:])]
        gaps[key].extend(intervals)
        nraw=x['high']['scanout']['sink_calls']-x['left']['scanout']['sink_calls']
        if key=='raw':
            # Left is intentionally acquired before the start and high a little
            # before the end. A boundary frame outside the marker can be encoded.
            # Compare every raw ticket in the exact marker against consumed
            # frames between bracketing snapshots; never treat setup as raw.
            assert x['left']['scanout']['source_clock']<cfg['start_ns']/1e6 and x['end']['scanout']['source_clock']>cfg['end_ns']/1e6
            assert nraw>10 and not x['rows']
            assert x['end']['scanout']['sink_calls']-x['left']['scanout']['sink_calls']==len(trial)
        else:
            assert nraw==0 and x['high']['scanout']['submits']>x['left']['scanout']['submits']
            times={v['ns'] for v in trial}
            for v in x['rows']:
                raw,ready,reply=v['info']
                assert raw<=ready<=reply
                assert round(raw*1e6) in times
                if not t0<=round(raw*1e6)<t1:continue
                latencies['to_image'].append(ready-raw)
                latencies['to_reply'].append(reply-ready)
                latencies['reply_to_canvas'].append(v['canvas']+offset-reply)
                latencies['to_canvas'].append(v['canvas']+offset-raw)
                latencies['headers_to_canvas'].append(v['canvas']-v['head'])
                if v.get('next'):latencies['to_animation_callback'].append(v['next']+offset-raw)
            assert len(x['rows'])>12
        row=dict(tag=tag,mode=key,changes=len(moved),received=len(samples),fps=round(len(moved)/5.5,4),
                 client=len(x['rows']),input=x['sent'],clock_drift_ms=round(abs(before['delta']-after['delta']),3),
                 rtt_ms=round(max(before['rtt'],after['rtt']),3))
        by_section.append(row)
        totals[key].update(changes=len(moved),frames=len(samples),seconds=5.5,blocks=1)
    result={}
    for mode in ('web','raw'):
        c=totals[mode]
        result[mode]=dict(c,changed_fps=round(c['changes']/c['seconds'],4),
                          received_fps=round(c['frames']/c['seconds'],4),gaps=stats(gaps[mode]))
    return dict(run=folder.name,kind=kind,order=order,blocks=by_section,totals=result,
                raw_gain_pct=round((result['raw']['changed_fps']/result['web']['changed_fps']-1)*100,2),
                times={k:stats(a) for k,a in latencies.items()},
                hashes=files,note="Raw: a headless full memory consumer, NOT physical presentation. Web: timed from ring receipt through the actual canvas draw. Same content marker both sides; clock estimates from minimum HTTP RTT, not photon timing.")

if __name__=='__main__':
    if not __debug__:sys.exit('Do not disable assertions')
    folder=ROOT/'wsm-logs'/sys.argv[1]
    assert folder.resolve()==folder and folder.parent==ROOT/'wsm-logs'
    for k in sys.argv[2:]:
        assert k in ('drag','scroll')
        o=compute(folder,k)
        v=folder/f'screen-comparison-{k}.json'
        if v.exists():assert read(v)==o
        else:v.write_text(json.dumps(o,indent=2)+'\n')
        print(k,o['raw_gain_pct'],o['totals'],o['times'])
