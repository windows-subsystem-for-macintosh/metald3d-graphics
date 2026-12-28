#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Recompute the isolated mip, window and integrated scanout tests from local receipts."""
from pathlib import Path
import json, subprocess as sp, sys, tempfile,struct
from verify_g6 import ROOT, LOG, RELEASE, BANK, SOURCE, rows, read, events, record, sha, check, records, LIGHT, TRI, comparison, base

COST=LOG/'wsm-g3-v25-20261227-052643-28cdea'
REPEAT=LOG/'wsm-g3-v25-20261227-123331-3b72b0'
CORE=ROOT/'MetalD3D'
OPS=Path(__file__).resolve().parent
TX=OPS/'txn-render'
PKG=BANK.parent/'pkg-d'
COMPACT='1c13a7e6a19b763c08dc54e84e49fe24dbf6f1e8'


def components():
    doc=read(PKG/'manifest.json')
    stable=read(BANK/'manifest.json')
    assert doc['count']==stable['count']==126 and doc['pairs']==5
    keys=doc['sha256']
    assert keys.keys()==stable['sha256'].keys()
    changes={k for k in keys if keys[k]!=stable['sha256'][k]}
    plans=[k for k in changes if k.endswith('.bind')]
    assert len(plans)==1 and len(changes)==3
    assert changes=={'r1/libmetald3d.so','r1/policy.txt',plans[0]}
    for k,v in keys.items():
        f=PKG/k
        assert f.resolve()==f and sha(f)==v
    plan=(PKG/plans[0]).read_bytes()
    old=(BANK/plans[0]).read_bytes()
    assert plan[:20]==old[:20] and plan[24:-16]==old[24:] and struct.unpack_from('<4I',plan,len(plan)-16)==(31,0,4,0)
    assert sha(record(BANK.parent/'b11.so'))==keys['r1/libmetald3d.so']
    assert sha(record(PKG/'r1/policy.txt'))==keys['r1/policy.txt']
    def git(*args):return sp.check_output(['git',*args],cwd=CORE)
    import tarfile
    tar=record(BANK.parent/'b11.so.tgz')
    with tarfile.open(tar,'r:gz') as archive:
        sources=[m for m in archive.getmembers() if m.isfile()]
        assert len(sources)==13 and any(m.name=='runtime/wsm/backend.cpp' for m in sources)
        for member in sources:
            assert member.name.startswith('runtime/') and '..' not in member.name
            assert archive.extractfile(member).read()==git('show',COMPACT+':'+member.name)
    build=record(TX/'BUILD-COMPACT.txt').read_text()
    assert sha(tar) in build and keys['r1/libmetald3d.so'] in build
    refs=git('bundle','list-heads',str(LOG/'MetalD3D-WSM.bundle')).decode()
    assert COMPACT+' refs/heads/uniform-mip' in refs
    compiler=record(BANK.parent/'compact-compiler.py')
    assert compiler.read_bytes()==git('show',COMPACT+':src/metald3d/wsm/compile.py')
    files=git('diff','--name-only',SOURCE,COMPACT).decode().splitlines()
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp)
        previous={}
        for name in files:
            if name=='tests/test_mip.py':continue
            p=folder/name
            p.parent.mkdir(exist_ok=True,parents=True)
            previous[name]=git('show',SOURCE+':'+name)
            p.write_bytes(previous[name])
        patch=record(TX/'compact.diff')
        sp.run(['git','apply',str(patch)],cwd=temp,check=True)
        for name in files:assert (folder/name).read_bytes()==git('show',COMPACT+':'+name)
        sp.run(['git','apply','--reverse',str(patch)],cwd=temp,check=True)
        for name,value in previous.items():assert (folder/name).read_bytes()==value
        assert not (folder/'tests/test_mip.py').exists()
    return dict(branch=COMPACT,sha256=keys['r1/libmetald3d.so'],manifest=sha(PKG/'manifest.json'),
                compiler=sha(compiler),same_dxil=126,extra_bindings=1)


def lab(stem,order,off,on,folder=COST):
    result=comparison(folder,stem,order)
    observations=[]
    for i,s in enumerate(order):
        data=read(folder/'bench'/(stem+f'-{i+1}-{s}.json'))
        assert data['mode']=='calculator' and not data['errors']
        rev=off if s=='a' else on
        for r in data['rounds']:
            assert 519<=r['base']<=531 and not r['missing']
            before,after=(r[k]['metal'] for k in ('initial','final'))
            if rev==0:
                assert before is None and after is None
                continue
            assert after['mode']=='active' and after['revision']==rev and after['errors']==0
            assert after['submits']>0 and after['ticks']>0 and after['taken']>0
            if before:
                assert before['revision']==rev
                assert all(after[k]>before[k] for k in ('taken','submits','ticks','opportunities'))
                observations.append(dict(group=s,draws=after['taken']-before['taken'],
                                          submits=after['submits']-before['submits'],frames=r['frames']))
            else:
                # When a different library is first loaded, the previous badge
                # is deliberately hidden. Such trials are not counter deltas.
                assert stem=='lean-paired' and r is data['rounds'][0]
    assert observations
    return dict(a=off,b=on,results=result,valid_deltas=observations)


def application(stem,order,kind):
    res=comparison(REPEAT,stem,order)
    assert res['mode']==kind
    gpu=0
    for i,group in enumerate(order,1):
        label=f'{stem}-{i}-{group}'
        doc=read(REPEAT/'bench'/(label+'.json'))
        points=([(doc['start'],doc['end'])] if kind=='drag' else
                [(item['initial'],item['final']) for item in doc['rounds']])
        for start,end in points:
            assert start['aqua']==end['aqua']=='desktop' and start['frames']<end['frames']
            a,b=start['metal'],end['metal']
            if group=='a':
                assert a is None and b is None
            else:
                assert a['revision']==b['revision']==14 and a['mode']==b['mode']=='active'
                assert not a['errors'] and not b['errors']
                assert all(b[key]>a[key] for key in ('taken','submits','ticks','opportunities'))
                gpu+=b['taken']-a['taken']
        for r in doc['rounds']:
            obs=r['frames'] if kind=='drag' else r['samples']
            assert all(b['seq']>a['seq'] for a,b in zip(obs,obs[1:]))
            if kind=='drag':
                assert all(-300<a['x']<300 for a in obs)
                assert sum(a['x']!=b['x'] for a,b in zip(obs,obs[1:]))==round(r['motionFPS']*r['ms']/1000)
            else:
                assert sum(a['d']>1 for a in obs)==r['motion']
        record(REPEAT/'bench'/(label+'-after.png'))
    assert gpu>0
    return dict(results=res,retired=gpu)


def audit():
    st,c=base(COST)
    assert st['renderer']=='lab'
    commands=[read(COST/f'md-{n}.json') for n in range(1,15)]
    launch=commands[13]['source']
    assert launch[:2]==['b11.so','ir6']
    assert launch[2].split()==['active','0',*(PKG/'r1/policy.txt').read_text().split()[1:]]
    import deploy_md
    import hashlib
    payload=deploy_md.make(*launch)
    assert hashlib.sha256(payload).hexdigest()==commands[13]['sha256']
    compare=[x for x in events(COST,'cmp') if x.get('rev')=='8']
    stats=[x for x in events(COST,'stat') if x.get('rev')=='8'][-1]
    assert int(stats['verified'])==int(stats['narrowed'])==60 and int(stats['taken'])==0
    valid=[int(x['max']) for x in compare if x.get('max','').isdigit()]
    assert len(valid)>=55 and max(valid)<=2
    # Keep the earlier incomplete seven blocks as evidence, but don't mix boots.
    interrupted=sorted((COST/'bench').glob('compact-final-*.json'))
    assert len(interrupted)==7
    for f in interrupted:record(f)
    r,trace=base(REPEAT)
    assert r['renderer']=='lab' and read(REPEAT/'md-14.json')==commands[13]
    live=[x for x in events(REPEAT,'stat') if x.get('rev')=='14'][-1]
    assert int(live['taken'])>0 and int(live['narrowed'])>0 and int(live['errors'])==0
    assert int(live['desc_writes'])+int(live['desc_reused'])==8*int(live['taken'])
    return dict(run=COST.name,samples=len(valid),max_error=max(valid),narrowed=int(live['narrowed']),
                active=int(live['taken']),descriptor_updates=int(live['desc_writes']),empty_reuse=int(live['desc_reused']),
                finder=application('compact-finder','abba','drag'),
                safari=application('compact-scroll','baab','scroll'),
                comparison=lab('compact-final','abbabaab',0,14,REPEAT),repeat=REPEAT.name,repeat_seconds=trace['seconds'],
                pilot=lab('lean-five','abba',0,12),switch=lab('lean-paired','baab',13,12),
                desktop_s=c['seconds'])

def integrated(folder):
    st=read(folder/'status.json')
    assert st['desktop'] and st['login_attempts']==1 and st['exit']==0 and st['stopped'] and st['after_verified']
    assert st['renderer']=='adaptive' and st['scanout_mode']=='adreno' and st['compiler_exit']==0 and st['demo']
    m=read(folder/'panel/metal-state.json')
    assert m==st['metal'] and m['errors']==0 and m['dynamic']>0 and m['taken']>=m['dynamic']
    assert m['opportunities']==m['taken']+m['memo']+m['software']
    assert min(m['submits'],m['ticks'],m['frequency'],m['learned'])>0
    stats=events(folder,'stat')[-1]
    assert int(stats['taken'])==m['taken'] and int(stats['narrowed'])>0
    writes,skips=int(stats['desc_writes']),int(stats['desc_reused'])
    assert writes>0 and skips>0 and writes+skips==8*(m['taken']+m['checks'])
    display=rows(folder/'panel/scanout.jsonl')[-1]
    assert st['scanout']==display and display['calls']==display['shared']==display['submits']
    assert display['published']>0 and display['gpu_ms']>0 and display['errors']==0
    assert LIGHT in {x.get('id') for x in events(folder,'promote')}&{x.get('id') for x in events(folder,'select')}
    log=record(folder/'render.log').read_text()
    assert 'Adreno(TM) 8cx Gen 3 hardware=1' in log and 'md3d fault=' not in log
    assert any(x['values'][0]==1 and x['values'][-1]==0 for x in rows(folder/'panel/scene.jsonl'))
    assert any(x['values']==[3,2,0,23,211,175,255,18,38,65,255] for x in rows(folder/'panel/webgl.jsonl'))
    assert any(x['values'][0]==1 and x['values'][-1]>100 for x in rows(folder/'panel/webkit.jsonl'))
    continuity=check(folder)
    assert not continuity['bad_polls'] and not continuity['counter_regressions']
    record(folder/'continuity.json')
    record(folder/'live-compiler.jsonl')
    observed=read(folder/'browser/browser-report.json')
    seq=rows(folder/'browser/browser-samples.jsonl')
    assert observed['elapsed_ms']>=600000 and not observed['errors'] and not observed['regressions']
    assert len(seq)==observed['total']==observed['displayed']
    assert all(x['visible'] and x['w']==1280 and x['h']==800 for x in seq)
    assert all(x['frame']<=y['frame'] for x,y in zip(seq,seq[1:]))
    same=read(folder/'browser/delta-check.json')
    assert len(same['records'])==5 and not same['errors'] and not same['local']
    assert all(x['any']==0 and x['worst']==0 for x in same['records'])
    for label in ('dual-calc-sum','dual-idle-menu','dual-idle-esc'):
        d=read(folder/'browser'/(label+'.json'))
        assert not d['errors'] and d['actions'] and all(x==204 for x in d['actions']) and d['after']['frames']>d['before']['frames']
        record(folder/'browser'/(label+'.png'))
    for label in ('dual-light','dual-web','dual-drag','dual-click','dual-calc','timed-drag'):
        d=read(folder/'bench'/(label+'.json'))
        assert not d['errors'] and d['run']==folder.name
        record(folder/'bench'/(label+'-after.png'))
    for label in ('drag','lights','web'):record(folder/('cost-'+label+'.json'))
    return dict(run=folder.name,counters=m,scanout=display,writes=writes,reuse=skips,narrowed=int(stats['narrowed']),
                visible=observed['displayed'],viewer_ms=observed['elapsed_ms'],pixel_checks=len(same['records']),
                deferred=int(stats['deferred']),avoided_percent=round(100*skips/(writes+skips),2),
                display_seconds=continuity['seconds'],polls=continuity['polls'])


def main(folder):
    if not __debug__:sys.exit('Do not disable assertions')
    assert folder.parent==LOG and folder.resolve()==folder and folder.name.startswith('wsm-g3-v25-')
    data=dict(sources=components(),calibration=audit(),dual=integrated(folder))
    for f in ['COMPACT-TESTS.txt','CORE-TESTS.txt','RELEASE-CHECKS.txt','BUILD-COMPACT.txt','REBUILD.txt','BUILD-MESA.txt']:
        record(TX/f)
    for f in [OPS/'verify_compact.py',OPS/'calculator.cjs',OPS/'deploy_md.py',OPS/'build_gpu.py',LOG/'MetalD3D-G6-evidence.json',LOG/'MetalD3D-WSM.bundle']:
        record(f)
    for file in (OPS/'autologin.py',OPS/'restore_calculator.cjs',OPS/'txn-desktop/regression.py',
                 OPS/'txn-desktop/autologin.diff',OPS/'txn-desktop/ROLLBACK.sh',OPS/'txn-desktop/RELEASE-CHECKS.txt'):
        record(file)
    data['files']=records
    out=LOG/'MetalD3D-Compact-evidence.json'
    raw=json.dumps(data,indent=2,sort_keys=True)+'\n'
    if out.exists():assert out.read_text()==raw
    else:out.write_text(raw)
    print('Verified',len(records),'artifacts',sha(out))
    print('Static motion gain',data['calibration']['comparison']['results']['fps_gain_pct'])
    print(data['dual']['counters'],data['dual']['scanout']['submits'],data['dual']['deferred'])

if __name__=='__main__':main(LOG/sys.argv[1])
