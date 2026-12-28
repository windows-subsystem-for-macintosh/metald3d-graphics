#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independently replay frame, counter and dispatch assertions on retained local evidence."""
from summarize import ROOT, HERE, sha, read, samples, combine, verify
import json, re, sys
import measure
from verify_display import check
LOG=ROOT/'wsm-logs'
MAIN=LOG/'wsm-g3-v26-20261227-125309-5fe7e5'
HIGH=LOG/'wsm-g3-v26-20261227-130734-4381ba'
BASE=LOG/'wsm-g3-v25-20261227-124158-6be0ff'
STAGE=LOG/'wsm-g3-v26-20261227-131419-703573'
RUN=ROOT/'gpu-ops/g3/v26'
files={}

def keep(p):
    assert p.resolve()==p and p.is_relative_to(ROOT)
    files[p.relative_to(ROOT).as_posix()]=sha(p)
    return p

def check_session(d,rate):
    s=read(keep(d/'status.json'))
    assert d.name==s['run'] and s['exit']==0 and s['after_verified'] and s['stopped']
    assert s['kernel']=='13a11ed951f2ad6bb9a66993ebf854848e7a92cb9bffea35ebdd3c23f2dc3e05'
    assert s['desktop'] and s['login_attempts']==1 and s['refresh']==rate and 'IDROID_REFRESH='+str(rate) in s['env']
    log=keep(d/'render.log').read_text()
    assert 'md3d adapter=Qualcomm(R) Adreno(TM) 8cx Gen 3 hardware=1 timestamp_hz=19200000' in log
    assert 'md3d fault=' not in log and 'md3d error=' not in log
    scan=read(keep(d/'status.json'))['scanout']
    assert scan['mode']=='adreno' and scan['shared']==scan['calls']==scan['submits']>0 and scan['gpu_ms']>0 and not scan['errors']
    c=read(keep(d/'continuity.json'))
    assert json.loads(json.dumps(check(d)))==c and not c['bad_polls'] and not c['counter_regressions']
    return dict(run=d.name,refresh=s['refresh'],scanout=scan,seconds=c['seconds'],polls=c['polls'],exit=s['exit'])

def main60():
    summary=check_session(MAIN,60)
    assert summary['seconds']>=600
    s=read(MAIN/'status.json')
    assert s['compiler_exit']==0 and s['renderer']=='adaptive'
    m=read(keep(MAIN/'panel/metal-state.json'))
    assert m==s['metal'] and not m['errors'] and m['taken']+m['software']+m['memo']==m['opportunities']
    assert m['taken']>=m['dynamic']>0 and m['ticks']>0 and m['frequency']==19200000
    assert m['checks']>=m['learned']*4
    modes={}
    for case in ('frame','web','light','calc','touch','width'):
        stem='sixty-'+case
        trial=verify(MAIN,stem)
        assert trial==read(keep(MAIN/(stem+'-verified.json')))
        assert trial['adapter']==sha(keep(HERE/'build/lvp-perf.so')) and trial['refresh']==60
        for k,digest in trial['hashes'].items():assert sha(keep(MAIN/k))==digest
        for i,group in enumerate(trial['order'],1):
            obj=read(MAIN/'bench'/(stem+f'-{i}-{group}.json'))
            if case=='touch':continue
            for r in obj['rounds']:
                sam=r['frames'] if obj['mode']=='drag' else r['samples']
                assert all(b['seq']>a['seq'] for a,b in zip(sam,sam[1:]))
                if case=='frame' or case=='width':
                    assert all(abs(x['x'])<300 for x in sam) and len(sam)==r['count']
                    assert sum(b['x']!=a['x'] for a,b in zip(sam,sam[1:]))==round(r['motionFPS']*r['ms']/1000)
                elif case=='web':assert sum(x['d']>1 for x in sam)==r['motion']
                elif case=='light':assert sum(x['diff']>1 and x['lit']>60 and x['dark']>350 for x in sam)==r['motion']
        modes[case]=trial
    ui=read(keep(MAIN/'browser/delta-check.json'))
    assert len(ui['records'])==5 and not ui['errors'] and all(not z['any'] for z in ui['records'])
    sched=re.findall(r'md3d schedule policy=(\d+) scenes=(\d+) solo=(\d+)',(MAIN/'render.log').read_text())
    assert {p for p,a,b in sched}>={'16','23','31'} and int(sched[-1][2])>0
    summary.update(metal=m,schedule=sched[-1],workloads=modes)
    return summary

def versus(d,stem,order,ra,rb):
    result=measure.compare(d,stem,order)
    assert result==read(keep(d/(stem+'-result.json')))
    draws=[]
    for block in result['blocks']:
        f=keep(d/'bench'/block['input']);assert sha(f)==block['sha256']
        v=read(f)
        r=ra if block['group']=='a' else rb
        observations=([(v['start'],v['end'])] if v['mode']=='drag'
                      else [(z['initial'],z['final']) for z in v['rounds']])
        for a,b in observations:
            assert a['aqua']==b['aqua']=='desktop' and a['power'] and b['connected']
            assert b['scanout']['submits']>a['scanout']['submits'] and not b['scanout']['errors']
            x,y=a['metal'],b['metal']
            if not r:
                assert not x and not y
            else:
                assert y['revision']==r and y['mode']=='active' and y['taken']>0 and not y['errors']
                if x:
                    assert x['revision']==r and y['taken']>x['taken'] and y['ticks']>x['ticks']
                    draws.append(dict(group=block['group'],retired=y['taken']-x['taken'],submits=y['submits']-x['submits']))
    assert draws
    return dict(report=result,counts=draws)

def high120():
    q=check_session(HIGH,120)
    q['hardware']=versus(HIGH,'actual-metal','baab',0,14)
    assert len(q['hardware']['counts'])==2
    assert read(keep(HIGH/'md-14.json'))['sha256']=='97fb03cfe5aa8161eff52ada281e632f70ba6ae1d761668b71c8a05b5b5f9199'
    shadow=[dict(t.split('=',1) for t in x.split() if '=' in t) for x in (HIGH/'render.log').read_text().splitlines() if 'md3d cmp rev=15 ' in x]
    candidate=[int(x['max']) for x in shadow if 'max' in x and x.get('id','').endswith('bbabdb5907be')]
    q.update(unsupported_delta=max(candidate),comparisons=len(candidate))
    return q

if __name__=='__main__':
    if not __debug__:sys.exit('assertions required')
    values=dict(sixty=main60(),high=high120())
    for key in ('web','drag','lights'):
        keep(BASE/f'cost-{key}.json')
        values['sample_'+key]=combine(samples(BASE,key,10))
    for p in (ROOT/'WSM-MetalD3D-Fast.cmd',ROOT/'WSM-MetalD3D.cmd',HERE/'timing.py',HERE/'summarize.py',HERE/'bench.cjs',RUN/'runner.py',RUN/'start_desktop.py',RUN/'refresh.patch',RUN/'stage.py',RUN/'launch_wsl.py',HERE/'txn-fps/REBUILD.txt'):
        keep(p)
    print(len(files),'items verified')
    print('60 hz',values['sixty']['seconds'],values['sixty']['metal']['taken'])
    print('120 hz',values['high']['hardware']['report']['fps_gain_pct'])
    if '--write' in sys.argv:
        values['files']=files
        out=LOG/'MetalD3D-G8-evidence.json'
        data=json.dumps(values,indent=2,sort_keys=True)+'\n'
        if out.exists():assert out.read_text()==data
        else:out.write_text(data)
        print(out,sha(out))
