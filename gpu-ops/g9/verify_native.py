#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reopen the artifacts, verified shader clocks, handoff tests, live window tests and package."""
from pathlib import Path
import hashlib,json,re,subprocess as sp,sys,zipfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
G8=HERE.parent/'g8'
LOG=ROOT/'wsm-logs'
V26=HERE.parent/'g3/v26'
sys.path.insert(0,str(G8))
from screen_report import compute
from summarize import verify
from verify_display import check

CAP=LOG/'wsm-g3-v26-20261227-125309-5fe7e5'
RAW=LOG/'wsm-g3-v26-20261227-132452-b20596'
RUN=LOG/'wsm-g3-v26-20261227-133759-46db8f'
AUTO=LOG/'wsm-g3-v26-20261227-134528-6613b0'
FAILED=LOG/'wsm-g3-v26-20261227-131419-703573'
out=LOG/'WSM-Native-evidence.json'
artifacts={}
def mark(p):
    assert p.resolve()==p and p.is_relative_to(ROOT) and p.is_file() and p.stat().st_size
    artifacts[p.relative_to(ROOT).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
    return p
def digest(p):
    mark(p)
    return artifacts[p.relative_to(ROOT).as_posix()]
def load(p):return json.loads(mark(p).read_text(encoding='utf-8-sig'))
def session(d):
    st=load(d/'status.json')
    assert st['run']==d.name and st['desktop'] and st['exit']==0 and st['stopped'] and st['after_verified']
    assert st['compiler_exit']==0 and st['login_attempts']==1
    log=mark(d/'render.log').read_text()
    assert 'Adreno(TM) 8cx Gen 3 hardware=1 timestamp_hz=19200000' in log
    assert 'md3d fault=' not in log and 'md3d error=' not in log
    m=load(d/'panel/metal-state.json')
    assert m==st['metal'] and m['errors']==0 and m['taken']>0 and m['ticks']>0
    assert m['opportunities']==m['taken']+m['memo']+m['software']
    s=st['scanout']
    assert s['calls']==s['submits']==s['shared'] and not s['errors']
    return st

def receipt(name,arch,n,visible_path):
    r=load(HERE/'receipts'/(name+'.json'))
    assert r['exit']==0
    assert digest(HERE/'build'/arch/'WSMWindow.exe')==(r.get('file') or r['sha256']).lower()
    msg=r.get('result') or r['stdout']
    assert 'hardware=1' in msg and 'PASS ' in msg
    if arch=='arm64':assert 'Adreno' in msg
    kv={k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',msg)}
    assert kv['Present']==(n if visible_path else 0)
    assert kv['readbacks']==n and kv['matched_bytes']==n*4096000
    return kv

def audit():
    assert __debug__
    data={}
    for d in (RUN,AUTO,CAP,RAW):session(d)
    data['native']=session(RUN)['scanout']
    assert data['native']['native']==data['native']['native_acked']>0
    data['render']=session(RUN)['metal']
    assert data['render']['dynamic']>0
    assert any(json.loads(x)['values'][0]==1 and json.loads(x)['values'][-1]==0 for x in mark(RUN/'panel/scene.jsonl').read_text().splitlines())
    assert all(not x['any'] for x in load(RUN/'browser/delta-check.json')['records'])
    assert load(RUN/'continuity.json')['bad_polls']==0
    mark(RUN/'browser/arm-light-view.jpg')
    tests={}
    for nm,arch,count,swap in [('x64-raw','x64',1,True),('x64-jpeg','x64',1,True),('x64-direct-20','x64',20,True),
                            ('x64-present-30','x64',30,True),('x64-patch-60','x64',60,True),
                            ('arm-surface','arm64',4,False),('arm-raw','arm64',1,False),
                            ('arm-live-60','arm64',60,False),('arm-browser-100','arm64',100,False)]:
        tests[nm]=receipt(nm,arch,count,swap)
    assert tests['x64-patch-60']['patches']>0
    rejected=load(HERE/'receipts/arm-synthetic.json')
    assert rejected['exit']==1 and '0x887a0022' in rejected['stderr']
    summary=mark(HERE/'receipts/automatic-test.txt').read_text(encoding='utf-8-sig')
    assert AUTO.name in summary and 'PASS Present=1' in summary and 'launcher-exit 0' in summary
    assert mark(HERE/'receipts/zip-check.txt').read_text(encoding='utf-8-sig').count('identical: True')==2
    assert 'Ran 6 tests' in mark(HERE/'receipts/receiver-tests.txt').read_text()
    assert 'OK' in (HERE/'receipts/receiver-tests.txt').read_text()
    data.update(tests=tests,session0=rejected['stderr'].strip())
    data['raw']={}
    for k in ('drag','scroll'):
        actual=compute(RAW,k)
        assert actual==load(RAW/('screen-comparison-'+k+'.json'))
        data['raw'][k]=actual
        for rel,h in actual['hashes'].items():assert digest(RAW/rel)==h
    data['cpu']=load(LOG/'MetalD3D-G8-evidence.json')
    for ref,h in data['cpu']['files'].items():assert digest(ROOT/ref)==h
    for k,v in data['cpu']['sixty']['workloads'].items():assert v==verify(CAP,'sixty-'+k)
    assert not load(FAILED/'EXPERIMENT_REJECTED.json')['accepted']
    assert '0x887a0020' in mark(FAILED/'render.log').read_text()
    data['zip']=digest(LOG/'WSM-D3D12-Window.zip')
    with zipfile.ZipFile(LOG/'WSM-D3D12-Window.zip') as f:
        assert not f.testzip() and len(f.namelist())==14
        for line in f.read('SHA256SUMS.txt').decode('ascii').splitlines():
            h,name=line.split('  ')
            assert hashlib.sha256(f.read(name)).hexdigest()==h
            if name.startswith('source/'):assert digest(HERE/name[7:])==h
            if name.endswith('.exe'):assert digest(HERE/'build'/name)==h
    data['bundle']=digest(LOG/'MetalD3D-Native.bundle')
    git=lambda *cmd:sp.check_output(['git',*cmd],cwd=ROOT/'MetalD3D')
    refs=git('bundle','list-heads',str(LOG/'MetalD3D-Native.bundle')).decode()
    assert '380a33ac2d1db103ef63a617c30294419651b993 refs/heads/native-window' in refs
    for rel in ('native_start.py','native_panel.py','window_host.py','window/main.cpp','window/channel.hpp','window/presenter.hpp','README.md','build.ps1'):
        assert mark(HERE/rel).read_bytes()==git('show','native-window:clients/WSMWindow/'+rel)
    for folder,y,diff in [(HERE/'txn-window',ROOT/'WSM-MetalD3D-Window.cmd','window.diff'),
                           (G8/'txn-fps',V26/'start_desktop.py','start_desktop.diff'),
                           (V26.parent/'v25/txn-render',V26.parent/'v25/runner.py','runner.diff'),
                           (V26.parent/'v25/txn-desktop',V26.parent/'v25/autologin.py','autologin.diff'),
                           (V26.parent/'v24/txn-gpu',V26.parent/'v24/runner.py','runner.diff')]:
        for p in (y,folder/diff,folder/'VERIFICATION.txt',folder/'ROLLBACK.sh'):mark(p)
        assert (folder/'ROLLBACK.sh').stat().st_mode & 0o111
    for name in ('mode.py','screen.cjs','screen_report.py','screen_control.py','display_study.py','verify.py','test_display.py','txn-fps/WORKLOG.md'):mark(G8/name)
    mark(LOG/'MetalD3D-WSM.md')
    data['files']=dict(artifacts)
    return data

if __name__=='__main__':
    if not __debug__:sys.exit('enable assertions')
    data=audit()
    raw=json.dumps(data,indent=2,sort_keys=True)+'\n'
    if out.exists():assert out.read_text()==raw
    elif '--write' in sys.argv:out.write_text(raw)
    print(len(artifacts),'files verified','native frames',data['native']['native'],'native and fallback checks passed')
    print('Window checksum',data['zip'])
