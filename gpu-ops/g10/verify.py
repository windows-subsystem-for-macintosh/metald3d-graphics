#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
from metrics import *
from zipfile import ZipFile
from collections import Counter
import subprocess
D=HERE/'receipts/mb-direct-03'
INITIAL=HERE/'receipts/mb-direct-02'
PRE=HERE/'receipts/mb-direct-01'
LAB=LOG/'wsm-g3-v26-20261227-135724-65e279'
PATH=LOG/'MateBook-Display-evidence.json'
files={}

def note(p):
    assert p.is_file() and p.resolve()==p and p.is_relative_to(ROOT)
    files[str(p.relative_to(ROOT))]=sha(p)
    return p

def profile():
    timeline=read(note(LAB/'cost-confirm-cycle.json'))['samples']
    frames=rows(D,'frames')
    result={}
    for tag,stages in [('finder',[5,6]),('safari',[7,8])]:
        points=[]
        for stage in stages:
            vals=[x for x in frames if x['stage']==stage]
            points.extend(v for v in timeline if v['a']['frames']>=vals[0]['seq'] and v['b']['frames']<=vals[-1]['seq'])
        assert points
        count=sum(x['b']['frames']-x['a']['frames'] for x in points)
        rate=count/sum(x['dt'] for x in points)
        row=dict(samples=len(points),frames=count,source_fps=value(rate))
        for k,filterfn in [('raster',lambda p:p['name'].startswith('llvmpipe-')),('gpu_host',lambda p:p['proc']=='gpu-host'),('window',lambda p:p['proc']=='WindowServer')]:
            row[k+'_cpu_core_ms']=value(sum(t['cpu'] for v in points for t in v['threads'] if filterfn(t))/count)
        for k in ['taken','software','memo','opportunities','ticks']:
            row[k]=value(sum(v['b']['metal'][k]-v['a']['metal'][k] for v in points)/count)
        row['gpu_draw_ms']=value(row.pop('ticks')*1000/points[0]['a']['metal']['frequency'])
        result[tag]=row
    return result

def verify():
    log=note(D/'result.txt').read_text()
    assert log.strip().endswith("PASS")
    assert 'session=1 console=1' in log and 'tech=2147483648' in log and 'internal=1' in log
    assert 'GPU=Qualcomm(R) Adreno(TM) 8cx Gen 3 flip=discard' in log
    assert 'apply120=0' in log and 'restore_result=0' in log
    assert 'refresh=120000/1000 hz=120' in log.split('active\n',1)[1].split('restored\n')[0]
    assert 'refresh=60000/1000 hz=60' in log.split('restored\n')[-1]
    assert 'ERROR:' not in log
    assert 'Adreno active=120Hz display=1600x2560 session=1 instances=1' in note(HERE/'receipts/mid-session.txt').read_text()
    portable=read(note(HERE/'receipts/portable.json'))
    assert portable['arm64/WSMWindow.exe']==sha(HERE/'build/arm64/WSMWindow.exe')
    assert read(note(HERE/'receipts/mb-direct-02.launch.json'))['sha256']==read(note(HERE/'receipts/mb-direct-03.launch.json'))['sha256']
    item=lambda label:int(re.findall(r'\b'+label+r'=(\d+)',log)[-1])
    assert item('desktop_ms')>=600000 and item('bad_heartbeats')==item('occluded')==item('input_failures')==0
    assert item('wheel')==8*360 and item('wheel_in')==item('wheel_out')==48*item('wheel') and item('merges')>0
    assert 'lost=164' in note(PRE/'result.txt').read_text()
    f,b,s,t,w=[rows(D,k) for k in ('frames','heartbeat','statistics','trials','witness')]
    for k in ('frames','heartbeat','statistics','trials','witness'):note(D/(k+'.csv'))
    assert len(t)==16 and [r['stage'] for r in t]==list(range(1,17))
    assert len(b)>580 and b[-1]['ms']-b[0]['ms']>=600000
    assert all(x['visible']==x['internal']==x['foreground']==x['connected']==1 and x['errors']==x['occluded']==0 for x in b)
    assert all(x['seq']<=y['seq'] and 0<y['ms']-x['ms']<3000 for x,y in zip(b,b[1:]))
    assert all(x['seq']<y['seq'] and x['id']<y['id'] for x,y in zip(f,f[1:]))
    assert all(x['id']<y['id'] for x,y in zip(s,s[1:]))
    assert len(set(x['seq'] for x in f))==len(f)
    assert all(x['id']<=item('retired') for x in s)
    assert len(f)==item('frames')==item('retired')
    displayed={row['id']:row for row in s}
    assert all(x['id'] in displayed and displayed[x['id']]['ms']>=x['ms'] for x in f if x['stage'])
    assert all(x['seq']+1==y['seq'] for x,y in zip(f,f[1:]))
    assert max(x['dropped'] for x in b)==0
    assert set(x['id'] for x in f)-set(displayed)=={f[-1]['id']} and f[-1]['stage']==0
    assert all(q['lost0']==q['lost1']==0 for q in t)
    assert all(x['occluded']==0 for x in f)
    assert len(s)>1000 and len(w)>=22
    good=[x for x in w if x['mae']<3 and x['over8']<x['pixels']/25]
    assert all(x['pixels']==1024000 for x in good)
    assert len(good)==len({x['label'] for x in w}) and good[-1]['ms']>600000
    for label in ('home','menu','escape','keyboard','finder-0','safari-top','safari-0','finder-3','safari-3','idle-menu','idle-return'):
        png=note(D/(label+'.png')).read_bytes()
        assert png.startswith(b'\x89PNG') and int.from_bytes(png[16:20],'big')==1280 and int.from_bytes(png[20:24],'big')==800
        assert label in [x['label'] for x in good]
    assert sha(D/'menu.png')!=sha(D/'escape.png') and sha(D/'safari-top.png')!=sha(D/'safari-0.png')
    init_status=note(INITIAL/'result.txt').read_text()
    assert 'ERROR: continuity failure' in init_status and 'bad_heartbeats=1' in init_status
    for label in ('frames','heartbeat','trials','statistics','witness'):note(INITIAL/(label+'.csv'))
    alltrials=[r for r in rows(INITIAL,'trials') if r['begin']<404863 and r['end']>404863]
    assert not alltrials
    prior=rows(INITIAL,'heartbeat')
    assert all(x['visible'] and x['internal'] and x['connected'] and not x['occluded'] for x in prior)
    missed=[x['ms'] for x in prior if not x['foreground']]
    assert len(missed)==1
    pilot={'samples':len(prior),'missing_focus':missed,'fps':measure(INITIAL)}
    perf=measure(D)
    for name,obj in perf.items():
        assert len(obj['trials'])==8 and 47.99<obj['duration']<49
        assert obj['confirmed_frames']==obj['frames']
        obj['events']=sum(x['sent'] for x in obj['trials'])
        obj['ack_inc_settle']=sum(x['acks_inc_settle'] for x in obj['trials'])
        assert obj['events']==(5760 if name=='finder' else 2880)
    st=read(note(LAB/'status.json'))
    assert st['refresh']==120 and 'IDROID_REFRESH=120' in st['env'] and st['renderer']=='adaptive'
    assert st['exit']==0 and st['stopped'] and st['after_verified'] and st['desktop'] and st['compiler_exit']==0
    m=read(note(LAB/'panel/metal-state.json'))
    assert m['taken']>0 and m['opportunities']==m['taken']+m['software']+m['memo'] and not m['errors']
    scan=st['scanout']
    assert scan['native']==scan['native_acked'] and scan['native']>1000 and not scan['errors']
    logsrc=note(LAB/'render.log').read_text()
    assert 'md3d fault=' not in logsrc and 'md3d error=' not in logsrc
    page=[json.loads(y)['values'] for y in note(LAB/'panel/webkit.jsonl').read_bytes().splitlines()]
    active=[a for a in page if a[0]==1 and a[1]>5000 and a[-1]>1000]
    assert len(active)>=8
    assert len([x for x in active if x[-1]>5000])>=8
    status=read(note(LAB/'continuity.json'))
    assert status['continuous_10min']
    cleanup=note(HERE/'receipts/cleanup.txt').read_text()
    assert all(k in cleanup for k in ['result=0','pending=0','clients=0','internal_hz=60'])
    shipped=read(note(HERE/'receipts/client-check.json'))
    assert 'client-exit=0 session=1' in shipped['result'] and shipped['sha256']==sha(note(HERE/'build/arm64/WSMWindow.exe'))
    run=read(note(HERE/'receipts/mb-direct-03.launch.json'))
    assert run['sha256']==sha(note(HERE/'build/arm64/WSMDisplay.exe'))
    z=note(LOG/'WSM-MateBook-G10.zip')
    with ZipFile(z) as ar:
        assert ar.testzip() is None
        for line in ar.read('SHA256SUMS.txt').decode().splitlines():
            h,n=line.split('  ');assert hashlib.sha256(ar.read(n)).hexdigest()==h
            if n.endswith('.exe'):assert sha(note(HERE/'build'/n))==h
            if n.startswith('source/'):assert sha(note(HERE/n[7:]))==h
    for n in ['measure.cpp','monitor.hpp','main.cpp','channel.hpp','presenter.hpp']:note(HERE/'window'/n)
    for n in ['txn/matebook.diff','txn/ROLLBACK.sh','txn/VERIFICATION.txt','txn/input.patch','txn/WORKLOG.md','metrics.py','receipts/zip-check.txt','build-measure.ps1','test_wheel.cpp','README.md']:
        note(HERE/n)
    for n in ('verify.py','report.py','txn/verify.py','receipts/mb-direct-01.launch.json','retire.py','cleanup.py'):note(HERE/n)
    for n in ('WSM-MateBook-120.cmd','WSM-MetalD3D-Window.cmd','gpu-ops/g9/txn-window/window.diff','gpu-ops/g9/txn-window/VERIFICATION.txt','gpu-ops/g9/txn-window/ROLLBACK.sh','wsm-logs/MetalD3D-MateBook.bundle','wsm-logs/WSM-Native.md'):note(ROOT/n)
    return dict(run=st['run'],duration_ms=item('desktop_ms'),checks=len(b),visible_checks=len(good),worst_mae=max(x['mae'] for x in good),
        screen_exact=sum(x['mae']==0 and x['over8']==0 for x in good),max_gap_ms=value(max(y['ms']-x['ms'] for x,y in zip(b,b[1:]))),
        unique=len(f),presents=item('retired'),observed=len(s),stats_errors=item('stats_errors'),input_acked=item('acked'),
        prior=pilot,wheel_messages=item('wheel'),merged=item('merges'),wheel_units=item('wheel_in'),workloads=perf,cost=profile(),metal=m,
        scanout=scan,valid_scroll_intervals=len(active),files=dict(files))

if __name__=='__main__':
    if not __debug__:sys.exit('assertions must be enabled')
    d=verify()
    print(d['duration_ms'],d['checks'],d['visible_checks'],len(files),'files')
    print({k:x['confirmed_fps'] for k,x in d['workloads'].items()})
    if '--write' in sys.argv:
        if PATH.exists():assert read(PATH)==d
        else:PATH.write_text(json.dumps(d,sort_keys=True,indent=2)+'\n')
        print(PATH,sha(PATH))
