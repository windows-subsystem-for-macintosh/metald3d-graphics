#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""A one-shot six-second sink test on this exact opt-in receiver, not a system monitor."""
from pathlib import Path
import hashlib,json,sys,re
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'g4'))
import link
from display_study import patch_panel

PROBE=r"""
import time,urllib.request
def check(condition):
    if not condition:raise SystemExit("not an active display study")
p=root.parent/'logs'/name
check(p.resolve()==p)
s=json.loads((p/'status.json').read_bytes())
check(s['run']==name and s['phase']=='boot' and s['demo'] and not s['stopped'] and s['renderer']=='adaptive')
check(s['volume']=='wsm-macos-data-g3-v10' and s['scanout_mode']=='adreno' and 'WSM_XFER=ring' in s['env'])
cid=s['container']
info=json.loads(sp.check_output(['docker','inspect',cid],timeout=5))[0]
check(info['Name']=='/'+name and info['State']['Running'] and info['Id']==cid and info['Image']==s['image'])
md=p/'md'
for src,dst in [(md,'/opt/wsm/md'),(p/'panel_accel.py','/opt/wsm/panel_accel.py')]:
    check(src.resolve()==src and any(m['Destination']==dst and m['Source']==str(src) and not m['RW'] for m in info['Mounts']))
check((md/'tune-opt-in').read_text()=='WSM26 experiment\n')
check(hashlib.sha256((p/'panel_accel.py').read_bytes()).hexdigest()==digest)
client=urllib.request.build_opener(urllib.request.ProxyHandler({}))
with client.open('http://127.0.0.1:8081/api/status',timeout=3) as r:live=json.load(r)
check(live['aqua']=='desktop' and live['connected'] and live['power'] and live['scanout']['mode']=='adreno')
check(live['width']==1280 and live['height']==800 and 'source_clock' in live['scanout'])
start=time.monotonic_ns()+1200000000
previous=md/'screen-span'
if previous.exists():
    check(previous.resolve()==previous and json.loads(previous.read_bytes())['end_ns']<time.monotonic_ns())
cfg=dict(start_ns=start,end_ns=start+6400000000,mode=mode,kind=kind,name=label)
temp=md/('span-'+os.urandom(5).hex())
with temp.open('x') as f:json.dump(cfg,f)
temp.replace(previous)
print(json.dumps(cfg))
"""
if __name__=='__main__':
    name,kind,mode,label=sys.argv[1:5]
    if not (re.fullmatch(r'wsm-g3-v26-\d{8}-\d{6}-[a-f0-9]{6}',name) and re.fullmatch('[a-z0-9-]{1,46}',label)
            and mode in ('web','raw') and kind in ('scroll','drag')):raise ValueError('arguments')
    digest=hashlib.sha256(patch_panel((HERE.parent/'g3/v26/panel_accel.py').read_bytes())).hexdigest()
    header='name=%r\nkind=%r\nmode=%r\nlabel=%r\ndigest=%r\n'%(name,kind,mode,label,digest)
    print(link.run(header+PROBE,True).decode().strip())
