#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bound the diagnostic time window; no data or code upload to a running app."""
import json,sys,re
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'g4'))
import link
ROOT=HERE.parents[1]
CONTROL=r"""
import time
def check(v):
 if not v:raise SystemExit("not an opted-in v26 profiling session")
p=root.parent/'logs'/run
check(p.resolve()==p)
s=json.loads((p/'status.json').read_bytes())
check(s['phase']=='boot' and not s['stopped'] and s['run']==run and s['demo'] and s['renderer']=='lab' and s['volume']=='wsm-macos-data-g3-v10')
check(hashlib.sha256((p/'inputs.json').read_bytes()).hexdigest()==s['inputs'])
manifest=json.loads((p/'inputs.json').read_bytes())['files']
md=p/'md'
check(md.resolve()==md and (md/'tune-opt-in').read_text()=="WSM26 experiment\n")
for k in ['md/tune-opt-in','lvp-md.so']:
 check(manifest[k]==hashlib.sha256((p/k).read_bytes()).hexdigest())
check(manifest['lvp-md.so']==diag)
cid=s['container']
info=json.loads(sp.check_output(['docker','inspect',cid]))[0]
check(info['Name']=='/'+run and info['State']['Running'] and info['Id']==cid and info['Image']==s['image'])
check(any(m['Source']==str(md) and m['Destination']=='/opt/wsm/md' and not m['RW'] for m in info['Mounts']))
gate=md/'tune'
check(gate.resolve()==gate and int(gate.read_text()) in (16,23,55,31,7))
before=int(gate.read_text())
file=p/'render.log'
def stamp():return dict(time=time.time(),end=file.stat().st_size)
start=stamp()
if v!=before:
 target=md/('next-'+os.urandom(8).hex())
 with target.open('x') as f:print(v,file=f)
 target.replace(gate)
time.sleep(.42)
mark=stamp()
check(int(gate.read_text())==v)
print(json.dumps(dict(before=before,current=v,pre=start,post=mark,revision=int((md/'revision').read_text()) if (md/'revision').is_file() else 0)))
"""
def flip(run,tag):
    v={'on':55,'off':23,'base':16,'wide':31,'quiet':7}[tag]
    digest=(HERE/'build/lvp-attribution.sha256').read_text().strip()
    return json.loads(link.run('run=%r\nv=%d\ndiag=%r\n'%(run,v,digest)+CONTROL,cap=True))

if __name__=='__main__':
    run,tag,label=sys.argv[1:]
    assert re.fullmatch('wsm-g3-v26-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}',run) and re.fullmatch('[a-z0-9-]+',label)
    result=flip(run,tag)
    with (ROOT/'wsm-logs'/run/'profile-windows.jsonl').open('a') as f:
        print(json.dumps(dict(**result,run=run,label=label,mode=tag)),file=f)
    print(json.dumps(dict(result,tag=tag,label=label)))
