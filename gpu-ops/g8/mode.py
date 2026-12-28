#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Change only the precompiled scheduling choices for one opt-in v26 test."""
import argparse,json,sys,re
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'g4'))
import link
MODES={'parallel':16,'solo':21,'wait':18,'hybrid':23,'wide':31,'bin1':19,'bin4':27,'profile':55}
PROBE="""
import time
def check(condition):
    if not condition:raise SystemExit('not an eligible benchmark')
def sha(p):
    check(p.resolve()==p and p.is_file())
    return hashlib.sha256(p.read_bytes()).hexdigest()
p=root.parent/'logs'/name
check(p.resolve()==p and p.is_dir())
s=json.loads((p/'status.json').read_bytes())
check(s['renderer'] in ('adaptive','hardware') and s['demo'] and s['phase']=='boot' and not s['stopped']
      and s['run']==name and s['volume']=='wsm-macos-data-g3-v10')
cid=s['container']
obj=json.loads(sp.check_output(['docker','inspect',cid],timeout=6))[0]
check(obj['State']['Running'] and obj['Name']=='/'+name and obj['Id']==cid and obj['Image']==s['image'])
md=p/'md'
check(md.resolve()==md and any(m['Source']==str(md) and m['Destination']=='/opt/wsm/md' and not m['RW'] for m in obj['Mounts']))
check(s['inputs']==sha(p/'inputs.json'))
manifest=json.loads((p/'inputs.json').read_bytes())['files']
for key in ('md/tune-opt-in','md/r1/libmetald3d.so','md/r1/mode.txt','md/revision','lvp-md.so'):
    check(sha(p/key)==manifest[key])
check((md/'tune-opt-in').read_text()=='WSM26 experiment\\n')
gate=md/'tune'
check(gate.resolve()==gate and gate.is_file() and gate.stat().st_size<10)
prev=int(gate.read_text())
check(prev in allowed and value in allowed)
if value!=prev:
    temp=md/('tune-'+os.urandom(5).hex())
    with temp.open('x') as f:f.write(str(value)+'\\n')
    temp.replace(gate)
time.sleep(.55)
check(int(gate.read_text())==value)
print(json.dumps(dict(run=name,hz=s['refresh'],before=prev,tune=value,adapter=manifest['lvp-md.so'],utc=time.time())))
"""
def switch(name,mode):
    if not re.fullmatch(r'wsm-g3-v26-\d{8}-\d{6}-[0-9a-f]{6}',name):raise ValueError('bad session name')
    raw=link.run('name=%r\nvalue=%d\nallowed=%r\n'%(name,MODES[mode],list(MODES.values()))+PROBE,cap=True)
    return json.loads(raw)
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('session')
    ap.add_argument('mode',choices=MODES)
    a=ap.parse_args()
    print(json.dumps(switch(a.session,a.mode)))
