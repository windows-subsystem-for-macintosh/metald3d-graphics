#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent audit of the original G5 measurements; no network or running guest needed."""
from pathlib import Path
import hashlib,json,sys,re
import measure
from verify_display import check

ROOT=Path(__file__).resolve().parents[3]
LOG=ROOT/'wsm-logs'
LEGACY=LOG/'wsm-g3-v25-20261227-031607-acef77'
WORK=LOG/'wsm-g3-v25-20261227-032913-ed70f6'
GL=LOG/'wsm-g3-v25-20261227-034554-b79d4e'
APP=LOG/'wsm-g3-v25-20261227-040059-ce29ae'
records={}
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def record(p):
    p=p.resolve(strict=True)
    assert p.is_file() and p.is_relative_to(ROOT)
    records[str(p.relative_to(ROOT))]=sha(p)
    return p
def read(p):return json.loads(record(p).read_bytes())
def rows(p):return [json.loads(x) for x in record(p).read_bytes().splitlines()]
def events(folder,marker):
    return [dict(col.split('=',1) for col in l.split() if '=' in col)
        for l in record(folder/'render.log').read_text().splitlines() if ' md3d '+marker+' ' in l]
def analyze():
    summary={}
    for folder in (WORK,GL,APP):
        s=read(folder/'status.json')
        assert s['run']==folder.name and s['scanout_mode']=='legacy' and s['desktop'] and not s['exit']
        assert s['stopped'] and s['after_verified'] and s['login_attempts']==1
        assert 'WSM_GPU=lavapipe' in s['env'] and 'LP_NUM_THREADS=6' in s['env'] and 'IDROID_REFRESH=24' in s['env']
        assert 'ADRENO_PASS' in record(folder/'selftest.txt').read_text()
        verify=check(folder)
        assert verify['continuous_10min'] and not verify['bad_polls']
        assert json.loads(json.dumps(verify))==read(folder/'continuity.json')
        assert not any('fault=' in line or 'error=ambiguous' in line for line in record(folder/'render.log').read_text().splitlines())
    controls=[]
    for d,step in ((WORK,'drag-quad'),(WORK,'web-quad'),(GL,'field-quad')):
        obj=measure.compare(d,step)
        assert obj==read(d/(step+'-result.json'))
        for f in obj['blocks']:assert sha(record(d/'bench'/f['input']))==f['sha256']
        assert obj['fps_gain_pct']>0 and obj['p95_drop_pct']>0
        controls.append(obj)
    summary['ab']=controls
    q=[x for x in events(GL,'cmp') if x['rev']=='1' and x['id']=='aecff89d2acc:c4ec6ec6b10e']
    assert len(q)==12 and all(x['n']=='3' and x['size']=='560x340' and x['diff']=='0' and
                               int(x['changed'].split(',')[0])>0 for x in q)
    selected={x['id'] for x in events(GL,'select') if x['rev']=='2'}
    assert selected=={'aecff89d2acc:c4ec6ec6b10e'}
    stats=[x for x in events(GL,'stat') if x['rev']=='2'][-1]
    assert int(stats['taken'])==int(stats['submits'])==277 and int(stats['verts'])==831
    assert int(stats['ticks'])>0 and stats['errors']=='0'
    outcomes=[x['values'] for x in rows(GL/'panel/webgl.jsonl')]
    assert outcomes[7]==[3,2,0,23,211,175,255,18,38,65,255]
    assert outcomes[8][0:2]==[4,2] and outcomes[8][-1]==0 and outcomes[8][3]+2==int(stats['taken'])
    summary['webgl']=dict(test='isolated 560x340 direct GL triangle',draws=277,vertices=831,max_channel_delta=0,
        comparisons=12,readback=outcomes[7],callbacks=outcomes[8][3],gpu_ticks=int(stats['ticks']))
    q=[x for x in events(GL,'cmp') if x['rev']=='4' and x['id']=='aecff89d2acc:242d3613ab3b']
    assert len(q)>=4 and all(int(x['max'])<=2 and int(x['changed'].split(',')[0])>0 for x in q)
    assert any(x['id']=='aecff89d2acc:242d3613ab3b' for x in events(GL,'promote') if x['rev']=='4')
    assert any(x['id']=='aecff89d2acc:242d3613ab3b' for x in events(GL,'select') if x['rev']=='4')
    summary['light_field']=dict(samples=len(q),max_delta=max(int(x['max']) for x in q),
        compile=next(x for x in rows(GL/'live-compiler.jsonl') if x['ps']=='242d3613ab3b'))
    spec=[x for x in events(WORK,'cmp') if x['rev']=='1' and x['aniso']=='8']
    summary['sampler']=dict(samples=len(spec),max_delta=max(int(x['max']) for x in spec),
        max_mae=max(float(x['mae']) for x in spec),max_gt8=max(int(x['gt8']) for x in spec))
    st=read(APP/'status.json')
    snap=read(APP/'panel/metal-state.json')
    assert st['renderer']=='adaptive' and st['compiler_exit']==0 and snap==st['metal']
    assert snap['taken']>0 and snap['opportunities']==snap['taken']+snap['software'] and snap['dynamic']>0 and snap['errors']==0
    assert snap['submits']>=1 and snap['frequency']==19200000 and snap['ticks']>0
    assert snap['checks']>=4*snap['learned'] and snap['learned']>=2
    latest=events(APP,'stat')[-1]
    assert all(int(latest[raw])==snap[k] for raw,k in [('taken','taken'),('draws','opportunities'),('ticks','ticks'),('auto_draws','dynamic'),('submits','submits')])
    assert all(any(x['id']==pair for x in events(APP,'promote')) for pair in ('aecff89d2acc:242d3613ab3b','aecff89d2acc:c4ec6ec6b10e'))
    b=read(APP/'browser/browser-report.json')
    samples=rows(APP/'browser/browser-samples.jsonl')
    assert len(samples)==b['total']==b['displayed'] and not b['regressions'] and not b['errors'] and b['elapsed_ms']>=600000
    assert all(v['visible'] and v['w']==1280 and v['h']==800 for v in samples)
    for n in ('idle-menu','idle-return'):
        x=read(APP/'browser'/(n+'.json'))
        assert x['actions'] and all(a==204 for a in x['actions']) and not x['errors'] and x['after']['frames']>x['before']['frames']
    raw=rows(APP/'live-compiler.jsonl')
    summary['production']=dict(metal=snap,rate=round(100*snap['taken']/snap['opportunities'],3),
        warmup_ms=read(APP/'panel/gate.json')['history'][-1]['elapsed_ms'],
        compiler=dict(compiled=sum(x['compiled'] for x in raw),skipped=sum(x['result']=='no' for x in raw)),
        browser_seconds=b['elapsed_ms']/1000,visible=b['displayed'],click=read(APP/'bench/prod-click12.json')['latency'])
    summary['runs']={k.name:str(k.relative_to(ROOT)) for k in (WORK,GL,APP)}
    for path in [GL/'browser/webgl-hardware-motion.jpg',GL/'browser/lights-adaptive.jpg',
        WORK/'browser/calc-200-state.jpg',APP/'bench/prod-light-warm-after.png',
        APP/'browser/idle-menu.png',APP/'browser/idle-return.png',APP/'panel/webkit.jsonl',
        APP/'panel/webgl.jsonl',APP/'panel/scene.jsonl',WORK/'panel/webkit.jsonl']:
        record(path)
    return summary
if __name__=='__main__':
    summary=analyze();summary['files']=records
    dest=LOG/'MetalD3D-G5-evidence.json'
    data=json.dumps(summary,indent=2,sort_keys=True)+'\n'
    if dest.exists():assert dest.read_text()==data
    else:dest.write_text(data)
    print('Verified %s files'%len(records),sha(dest))
    print(summary['sampler'])
    print(summary['production'])
