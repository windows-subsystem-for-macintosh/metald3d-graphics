#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the same timed inputs within one guest; CPU-core elapsed times are not additive wall times."""
from pathlib import Path
import hashlib,json,sys
import collections
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'gpu-ops/g3/v26'))
import measure

def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def samples(d,tag,threshold=6):
    f=d/f'cost-{tag}.json'
    v=read(f)
    assert v['run']==d.name and v['tag']==tag
    # Do not use selected CPU probe intervals to calculate the visible frame
    # rate. The independent frame-by-frame recordings are used for FPS.
    out=[]
    for s in v['samples']:
        a,b=s['a'],s['b']
        frames=b['frames']-a['frames']
        if frames<threshold:continue
        assert a['connected'] and b['connected'] and a['aqua']==b['aqua']=='desktop'
        st=collections.Counter()
        st.update(frames=frames,wall_ms=1000*s['dt'])
        for t in s['threads']:
            if t['proc']=='gpu-host':
                st['host_cpu']+=t['cpu']
                if t['name'].startswith('llvmpipe-'):
                    st['raster_cpu']+=t['cpu']
                    st['raster_switch']+=t['switches']
                    st['raster_ready']+=t['ready']
                if t['name']=='m2v-complete':st['complete_cpu']+=t['cpu']
            if t['proc']=='WindowServer':st['window_cpu']+=t['cpu']
        for block,keys in [('metal',('taken','ticks','submits','software','memo','dynamic','opportunities')),
                           ('scanout',('calls','gpu_ms','encode_ms','dispatch_ms','recv_ms','bytes'))]:
            if not a.get(block) or not b.get(block):continue
            assert not a[block]['errors'] and not b[block]['errors']
            for k in keys:
                q=b[block][k]-a[block][k]
                assert q>=0
                st[block+'_'+k]+=q
        if a.get('metal'):
            st['gpu_draw_ms']=1000*st.pop('metal_ticks')/b['metal']['frequency']
        out.append(st)
    return out

def combine(rows):
    counts=collections.Counter()
    for s in rows: counts.update(s)
    assert counts['frames']>0
    return dict(intervals=len(rows),frames=counts['frames'],per_frame={k:round(v/counts['frames'],4)
        for k,v in counts.items() if k!='frames'})


def verify(d,stem):
    f=d/f'{stem}-modes.jsonl'
    witness=[json.loads(b) for b in f.read_bytes().splitlines()]
    assert witness[-1]['restore']['tune']==23
    order=''.join(v['label'].split('-')[-1] for v in witness[:-1])
    ids=set();refresh=set()
    by_group={'a':[],'b':[]};flags={'a':set(),'b':set()};receipts={f.name:sha(f)}
    for i,o in enumerate(witness[:-1]):
        group=order[i];name=o['label']
        assert name==f'{stem}-{i+1}-{group}'
        x,y=o['before'],o['after']
        assert x['run']==y['run']==d.name and x['adapter']==y['adapter']
        assert x['tune']==y['before']==y['tune'] and o['retired']>0 and o['submits']>0
        assert x['utc']<y['utc']
        ids.add(x['adapter']);refresh.add(x['hz']);flags[group].add(o['current'])
        h=d/'bench'/(name+'.json')
        res=read(h)
        assert res['run']==d.name and res['label']==name and not res['errors']
        for p in (h,d/('cost-'+name+'.json')):receipts[str(p.relative_to(d))]=sha(p)
        by_group[group]+=samples(d,name,1 if o['kind']=='click' else 6)
    assert len(ids)==len(refresh)==1 and len(flags['a'])==len(flags['b'])==1
    if witness[0]['kind']=='click':
        measured={'a':[],'b':[]}
        for i,row in enumerate(witness[:-1]):
            q=read(d/'bench'/(row['label']+'.json'))
            values=[]
            for r in q['rounds']:
                assert r['delta'] and r['after']['seq']>r['before']['seq']
                assert abs(r['after']['t']-r['t']-r['delta'])<.006
                values.append(r['delta'])
            assert len(values)==q['latency']['n']==12
            measured[order[i]].extend(values)
        def rate(rows):
            return dict(n=len(rows),p50_ms=measure.percentile(rows,.5),p95_ms=measure.percentile(rows,.95))
        perf=dict(mode='click',control=rate(measured['a']),hardware=rate(measured['b']))
        perf['latency_change_pct']=round(100*(perf['hardware']['p50_ms']/perf['control']['p50_ms']-1),2)
    else:
        perf=measure.compare(d,stem,order)
        path=d/f'{stem}-result.json'
        assert perf==read(path)
        receipts[path.name]=sha(path)
    return dict(mode=perf['mode'],order=order,run=d.name,refresh=refresh.pop(),adapter=ids.pop(),
        a=flags['a'].pop(),b=flags['b'].pop(),fps=perf,totals={k:combine(v) for k,v in by_group.items()},hashes=receipts)


if __name__=='__main__':
    d=ROOT/'wsm-logs'/sys.argv[1]
    for stem in sys.argv[2:]:
        o=verify(d,stem)
        out=d/(stem+'-verified.json')
        b=json.dumps(o,sort_keys=True,indent=2)+'\n'
        if out.exists():assert out.read_text()==b
        else:out.write_text(b)
        print(d.name,stem,o['a'],o['b'],o['fps'].get('fps_gain_pct',o['fps'].get('latency_change_pct')),'%')
        for label,s in o['totals'].items():
            print(label,s['frames'],{k:round(v,2) for k,v in s['per_frame'].items()
                if k in ('host_cpu','raster_cpu','complete_cpu','window_cpu','gpu_draw_ms','raster_switch','metal_software','metal_taken','scanout_gpu_ms')})
