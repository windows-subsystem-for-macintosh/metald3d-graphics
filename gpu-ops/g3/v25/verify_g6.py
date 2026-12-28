#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Recheck retained device traces and visible frames; no VM or network required."""
import json
from verify_g5 import ROOT, LOG, records, read, rows, record, events, sha, check, measure
import subprocess
import sys

DEV=LOG/'wsm-g3-v25-20261227-042219-7e8ae3'
RB=LOG/'wsm-g3-v25-20261227-044553-537975'
MAIN=LOG/'wsm-g3-v25-20261227-045145-062704'
BANK=ROOT/'MetalD3D/build/wsm/pkg-b'
LIGHT='aecff89d2acc:242d3613ab3b'
TRI='aecff89d2acc:c4ec6ec6b10e'
SOURCE='71d6eaecbfc04137fba9c9b56ea9331fd1539c75'


def components():
    bundle=record(LOG/'MetalD3D-WSM.bundle')
    cwd=ROOT/'MetalD3D'
    head=subprocess.check_output(['git','bundle','list-heads',str(bundle),'HEAD'],cwd=cwd).decode().split()[0]
    assert head==SOURCE
    assert record(BANK.parent/'CURRENT').read_text().strip()=='pkg-b'
    doc=read(BANK/'manifest.json')
    assert doc['count']==126 and doc['pairs']==11
    for filename,digest in doc['sha256'].items():
        path=BANK/filename
        assert path.resolve()==path and path.is_relative_to(BANK) and sha(path)==digest
    assert sha(BANK/'r1/libmetald3d.so')==sha(record(BANK.parent/'b7.so'))
    assert sha(BANK/'lvp-md.so')==sha(record(BANK.parent/'lvp-group.so'))
    policy=record(BANK/'r1/policy.txt').read_text().split()
    assert policy[:5]==['4','0','96','resident','memo']
    assert len(policy[5:])==11
    return dict(source=head,bundle_sha256=sha(bundle),manifest=sha(BANK/'manifest.json'),
                adapter=doc['sha256']['lvp-md.so'],plugin=doc['sha256']['r1/libmetald3d.so'])


def base(d):
    s=read(d/'status.json')
    assert s['run']==d.name and s['exit']==0 and s['stopped'] and s['after_verified']
    assert s['desktop'] and s['login_attempts']==1 and s['scanout_mode']=='legacy'
    assert {'WSM_GPU=lavapipe','LP_NUM_THREADS=6','IDROID_REFRESH=24'}<=set(s['env'])
    log=record(d/'render.log').read_text()
    assert 'Adreno(TM) 8cx Gen 3 hardware=1 timestamp_hz=19200000' in log
    assert 'md3d fault=' not in log and 'md3d error=' not in log
    c=check(d)
    assert not c['bad_polls'] and not c['counter_regressions']
    assert json.loads(json.dumps(c))==read(d/'continuity.json')
    return s,c


def click(d,label):
    f=read(d/'bench'/(label+'.json'))
    assert not f['errors'] and f['run']==d.name and f['mode']=='click'
    values=[]
    for x in f['rounds']:
        assert x['after']['seq']>x['before']['seq'] and x['delta']>0
        assert abs(x['after']['t']-x['t']-x['delta'])<.006
        values.append(x['delta'])
    assert f['latency']['n']==len(values)
    assert f['latency']['p50']==measure.percentile(values,.50)
    assert f['latency']['p95']==measure.percentile(values,.95)
    return values


def production(d):
    s,c=base(d)
    assert s['renderer']=='adaptive' and s['compiler_exit']==0
    snap=read(d/'panel/metal-state.json')
    assert s['metal']==snap and not snap['errors']
    assert snap['opportunities']==snap['taken']+snap['memo']+snap['software']
    assert 0<snap['dynamic']<=snap['taken'] and snap['memo']>0 and snap['frequency']==19200000
    assert snap['checks']>=4*snap['learned'] and snap['learned']>=2
    stats=events(d,'stat')[-1]
    for a,b in [('taken','taken'),('draws','opportunities'),('cached','memo'),('auto_draws','dynamic'),
                ('submits','submits'),('ticks','ticks'),('verified','checks'),('promotions','learned')]:
        assert int(stats[a])==snap[b],(d.name,a,b)
    assert int(stats['links'])>0 and int(stats['surfaces'])>int(stats['submits'])
    assert int(stats['trimmed'])>0 and int(stats['errors'])==0
    programs=rows(d/'live-compiler.jsonl')
    light=next(x for x in programs if x['ps']==LIGHT.split(':')[1] and x['result']=='ok')
    selected={x['id'] for x in events(d,'select')}
    active={x['id'] for x in events(d,'promote') if int(x['compared'])>=4 and int(x['nonempty'])>=2}
    assert LIGHT in selected&active
    # Multiple writers can interleave on container stderr. No missing sample
    # is a zero. Report loss explicitly and check the separate promotion event.
    samples=[x for x in events(d,'cmp') if x.get('id')==LIGHT]
    observed=[int(x['max']) for x in samples if x.get('max','').isdigit() and 'software' in x]
    assert len(observed)>=4 and max(observed)<=2
    assert not any(x.get('id')==LIGHT for x in events(d,'demote'))
    return dict(run=d.name,mode=s.get('renderbox'),snap=snap,ratio=round(100*snap['taken']/snap['opportunities'],2),
                light=light,valid_light_samples=len(observed),incomplete_light_rows=len(samples)-len(observed),
                max_observed_light_delta=max(observed),compiled=sum(x['compiled'] for x in programs),cached=sum(x['cached'] for x in programs),
                refused=sum(x['result']=='no' for x in programs),desktop_s=c['seconds'],polls=c['polls'],
                links=int(stats['links']),surfaces=int(stats['surfaces']),trimmed=int(stats['trimmed']),
                startup_ms=read(d/'panel/gate.json')['history'][-1]['elapsed_ms'])


def comparison(folder,stem,order):
    results=measure.compare(folder,stem,order)
    assert results==read(folder/(stem+'-result.json'))
    for obj in results['blocks']:
        assert sha(record(folder/'bench'/obj['input']))==obj['sha256']
    return results


def experimental():
    s,c=base(DEV)
    assert s['renderer']=='training' and c['continuous_10min']
    comparisons={name:comparison(DEV,name,order) for name,order in [
        ('fused-drag','abba'),('fused-web','baab'),('chain-drag','baab'),('chain-quad','abba')]}
    for rev in (4,8,11,12):record(DEV/f'md-{rev}.json')
    by_surface=[x for x in events(DEV,'audit') if x['rev']=='8']
    stat=[x for x in events(DEV,'stat') if x['rev']=='8'][-1]
    assert int(stat['taken'])==0 and len(by_surface)==int(stat['verified'])==425
    assert int(stat['batches'])==len(set(x['submission'] for x in by_surface))
    combined=sum(1 for x in by_surface if int(x['segments'])>1)
    lines=[x for x in events(DEV,'stat') if x['rev']=='4']
    wide=read(DEV/'bench/wide4.json')
    assert wide['fps']<10 and not wide['errors']
    return dict(samples=len(by_surface),max_delta=max(int(x['max']) for x in by_surface),linked=int(stat['links']),
                surfaces_in_groups=combined,submits=int(stat['batches']),max_group=max(int(x['segments']) for x in by_surface),
                wide=dict(draws=int(lines[-1]['draws']),gpu=int(lines[-1]['taken']),fps=wide['fps']),controls=comparisons)


def local(d,stem):
    f=record(d/'bench'/(stem+'.json'))
    data,frames=measure.samples(f)
    record(d/'bench'/(stem+'-after.png'))
    return measure.summarize(frames)


def ordinary():
    obj=production(MAIN)
    assert obj['mode']=='compat' and obj['light']['cached']==2 and obj['light']['compiled']==0
    assert read(MAIN/'status.json')['demo']
    assert read(MAIN/'continuity.json')['continuous_10min']
    raw=rows(MAIN/'browser/browser-samples.jsonl')
    b=read(MAIN/'browser/browser-report.json')
    assert b['total']==b['displayed']==len(raw) and not b['errors'] and b['regressions']==0
    assert all(x['visible'] and x['w']==1280 and x['h']==800 and x['frame']>0 for x in raw)
    assert all(x['frame']<=y['frame'] for x,y in zip(raw,raw[1:]))
    assert b['elapsed_ms']==raw[-1]['ms']>=600000
    for label in ('final-sum','idle-menu','idle-return'):
        v=read(MAIN/'browser'/(label+'.json'))
        assert not v['errors'] and v['actions'] and all(x==204 for x in v['actions'])
        assert v['after']['frames']>v['before']['frames']
        record(MAIN/'browser'/(label+'.png'))
    assert TRI in {x['id'] for x in events(MAIN,'promote')}&{x['id'] for x in events(MAIN,'select')}
    outputs=[x['values'] for x in rows(MAIN/'panel/webgl.jsonl')]
    assert [3,2,0,23,211,175,255,18,38,65,255] in outputs
    assert any(x[:2]==[4,2] and x[-1]==0 for x in outputs)
    assert any(x['values'][0]==1 and x['values'][-1]==0 for x in rows(MAIN/'panel/scene.jsonl'))
    record(MAIN/'panel/webkit.jsonl')
    assert len(click(MAIN,'final-input'))==12
    obj.update(visible=b['displayed'],elapsed_ms=b['elapsed_ms'],click=read(MAIN/'bench/final-input.json')['latency'],
               workloads={stem:local(MAIN,'final-'+stem) for stem in ('drag','scroll','light')})
    return obj

def controlled(d,stem,order,kind):
    journal=rows(d/(stem+'-control.jsonl'))
    assert len(journal)==len(order)+1 and journal[-1]['restore']['revision']==1
    items=[];latency={'a':[],'b':[]}
    manifest=read(BANK/'manifest.json')
    for index,group in enumerate(order):
        item=journal[index]
        label=f'{stem}-{index+1}-{group}'
        assert item['group']==group and item['label']==label and item['kind']==kind
        for ev in [item['before'], item['after']]:
            assert ev['revision']==int(group=='b') and ev['run']==d.name
            assert ev['manifest']==sha(BANK/'manifest.json')
            assert ev['adapter']==manifest['sha256']['lvp-md.so']
            assert ev['plugin']==manifest['sha256']['r1/libmetald3d.so']
            assert ev['counters']['mode']=='adaptive' and ev['counters']['revision']==1
            assert not ev['counters']['errors']
        assert item['after']['utc']>item['before']['utc']
        f=read(d/'bench'/(label+'.json'))
        assert f['label']==label and f['run']==d.name and not f['errors'] and f['mode']==kind
        # Recompute motion from the observer's individual samples, rather
        # than accepting a single aggregate counter supplied by the page.
        if kind!='click':
            for r in f['rounds']:
                sample=r['frames'] if kind=='drag' else r['samples']
                assert all(y['seq']>x['seq'] and y['t']>x['t'] for x,y in zip(sample,sample[1:]))
                if kind=='drag':
                    assert all(-300<x['x']<300 for x in sample)
                    moved=sum(y['x']!=x['x'] for x,y in zip(sample,sample[1:]))
                    assert len(sample)==r['count'] and moved==round(r['motionFPS']*r['ms']/1000)
                elif kind in ('scroll','scene'):
                    if kind=='scene':
                        moves=[x for x in sample if x['diff']>1 and x['dark']>350 and x['lit']>60]
                    else:
                        moves=[x for x in sample if x['d']>1]
                    assert len(sample)==r['frames'] and len(moves)==r['motion']
                    assert [y['t']-x['t'] for x,y in zip(moves,moves[1:])]==r['intervals']
        pair=(item['before']['counters'],item['after']['counters'])
        points=[f['start'],f['end']] if kind in ('click','drag') else [v[k] for v in f['rounds'] for k in ('initial','final')]
        for p in points:
            assert p['power'] and p['connected'] and p['aqua']=='desktop'
            if group=='a':
                assert p['metal'] is None
            else:
                assert p['metal']['mode']=='adaptive' and p['metal']['revision']==1 and not p['metal']['errors']
        delta={k:pair[1][k]-pair[0][k] for k in ('taken','dynamic','software','memo','ticks','submits','opportunities')}
        assert all(v>=0 for v in delta.values()) and delta['taken']==item['draws']
        assert delta['opportunities']==delta['taken']+delta['software']+delta['memo']
        if group=='a':
            assert pair[0]==pair[1]
        else:
            assert delta['taken']>0 and delta['ticks']>0 and delta['submits']>0
            if kind=='scene': assert delta['dynamic']>=40
        if kind=='click':
            latency[group].extend(click(d,label))
        items.append(dict(label=label,group=group,delta=delta))
    if kind=='click':
        metrics={k:dict(n=len(v),p50_ms=measure.percentile(v,.50),p95_ms=measure.percentile(v,.95),max_ms=max(v))
                 for k,v in latency.items()}
    else:
        metrics=comparison(d,stem,order)
    return dict(stem=stem,order=order,kind=kind,counts=items,metrics=metrics)

RELEASE=LOG/'wsm-g3-v25-20261227-050333-ba35f7'

EARLY=[('release-drag','abba','drag'),('release-click','baab','click'),
       ('release-web','baab','scroll'),('release-light','abba','scene')]
QUIET=[('quiet-drag','abbabaab','drag'),('quiet-click','baab','click'),
       ('quiet-web','abbabaab','scroll'),('quiet-light','abba','scene'),('quiet-calc','baab','calculator')]


def warm(d,stem,order,kind):
    obj=controlled(d,stem,order,kind)
    a=rows(d/(stem+'-control.jsonl'))
    shapes=[x[k]['shape'] for x in a[:-1] for k in ('before','after')]
    shapes.append(a[-1]['restore']['shape'])
    assert all(s==shapes[0] for s in shapes),shapes
    # 32768-byte stdio buffer; last mandatory flush is line 179712.
    assert 179712<=shapes[0][0]<=180000 and shapes[0][1]>0
    obj['stable_shape_log']=shapes[0]
    return obj


def analyze():
    doc=dict(components=components(),experimental=experimental(),production=ordinary(),renderbox=production(RB))
    assert doc['renderbox']['mode']=='gpu' and doc['renderbox']['light']['compiled']>0
    for file in (RB/'browser/rb-calc-sum.png',RB/'browser/rb-calc-sum.json',RELEASE/'monitor-stats.txt'):
        record(file)
    assert len(click(RB,'rb-input'))==12
    doc['benchmark']=production(RELEASE)
    assert read(RELEASE/'status.json')['demo']
    assert doc['benchmark']['mode']=='compat'
    assert read(RELEASE/'continuity.json')['continuous_10min']
    doc['initial']=[controlled(RELEASE,*args) for args in EARLY]
    doc['sustained']=[warm(RELEASE,*args) for args in QUIET]
    for item in doc['sustained']:
        stem=item['stem']
        for j,name in enumerate(item['order'],1):
            label=f'{stem}-{j}-{name}'
            for phase in ('before','after') if item['kind']!='click' else ('click0','after'):
                record(RELEASE/'bench'/f'{label}-{phase}.png')
    for f in ('panel/scene.jsonl','panel/webkit.jsonl','panel/controls.jsonl'):
        record(RELEASE/f)
    for item in ('WSM-MetalD3D.cmd','MetalD3D/runtime/wsm/md_draw.inc','MetalD3D/runtime/wsm/backend.cpp',
                 'MetalD3D/runtime/wsm/gpu.hpp','MetalD3D/tools/live_worker.py','MetalD3D/src/metald3d/wsm/cache.py'):
        record(ROOT/item)
    v=ROOT/'gpu-ops/g3/v25'
    for item in ('runner.py','render.py','viewer.py','stage.py','start_desktop.py','live_stats.py',
                 'launch_wsl.py','switch_release.py','bench_release.cjs','calculator.cjs','scene.cjs',
                 'scroll.cjs','measure.py','verify_display.py','verify_g6.py','test_metal.py',
                 'txn-render/RELEASE-CHECKS.txt','txn-render/REBUILD.txt','README-MetalD3D.md',
                 'lab_page.py','lab_scene.py','lab_gl.py'):
        record(v/item)
    for item in (ROOT/'gpu-ops/g4/bench.cjs',LOG/'MetalD3D-G5-evidence.json'):
        record(item)
    return doc


if __name__=='__main__':
    if not __debug__:sys.exit('Do not disable assertions')
    doc=analyze()
    doc['files']=records
    dest=LOG/'MetalD3D-G6-evidence.json'
    raw=json.dumps(doc,sort_keys=True,indent=2)+'\n'
    if dest.exists():assert dest.read_text()==raw
    else:dest.write_text(raw)
    print('Checked',len(records),'items and local package manifest',sha(dest))
    print('Display',doc['production']['elapsed_ms'],doc['production']['visible'])
    for x in doc['sustained']:
        q=x['metrics']
        print(x['stem'],q.get('fps_gain_pct',q),x['stable_shape_log'])
