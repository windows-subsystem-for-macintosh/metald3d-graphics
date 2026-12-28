#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Only in an explicitly marked v25 benchmark. Flip the built-in 0/1 queue gate.
No driver upload, no changes to application data or production startup.
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(HERE.parents[1]/'g4'))
import link

# Only this session's writable host side of the read-only MD mount can be touched.
PROBE=r"""
import time
def check(condition):
    if not condition:
        raise SystemExit("not an eligible isolated benchmark")
def digest(path):
    check(path.is_file() and path.resolve()==path)
    return hashlib.sha256(path.read_bytes()).hexdigest()
p=root.parent/'logs'/run
check(p.resolve()==p and p.is_dir())
st=json.loads((p/'status.json').read_bytes())
check(st['renderer']=='adaptive' and st['demo'] is True and st['phase']=='boot' and
      not st['stopped'] and st['run']==run and st['volume']=='wsm-macos-data-g3-v10')
check(st['scanout_mode']=='legacy' and st['renderbox']=='compat' and
      'LP_NUM_THREADS=6' in st['env'] and 'IDROID_REFRESH=24' in st['env'])
check(digest(p/'inputs.json')==st['inputs'])
files=json.loads((p/'inputs.json').read_bytes())['files']
md=p/'md'
check(md.resolve()==md and digest(md/'ab-control')==files['md/ab-control'])
check((md/'ab-control').read_text().strip()==manifest)
check((md/'r1/mode.txt').read_text().startswith('adaptive '))
for key in ('lvp-md.so','md/r1/libmetald3d.so','md/r1/mode.txt','md/r1/policy.txt'):
    check(digest(p/key)==files[key])
check(files['md/r1/libmetald3d.so']==dll and files['lvp-md.so']==adapter)
info=json.loads(sp.check_output(['docker','inspect',st['container']],timeout=6))[0]
check(info['Name']=='/'+run and info['State']['Running'] and info['Id']==st['container'] and info['Image']==st['image'])
check(any(m['Destination']=='/opt/wsm/md' and not m['RW'] and m['Source']==str(md) for m in info['Mounts']))
gate=md/'revision'
check(gate.resolve()==gate and gate.is_file() and gate.read_text() in ('0\n','1\n'))
def counters():
    # The logs copy of the panel is made only after the isolated guest stops.
    # Read the atomic original even when the badge is hidden in software mode.
    raw=sp.check_output(['docker','exec',st['container'],'cat','/tmp/wsm15panel/metal-state.json'],
                        timeout=5,stdin=sp.DEVNULL)
    check(0<len(raw)<=1200)
    obj=json.loads(raw)
    check(obj['mode']=='adaptive' and obj['revision']==1 and obj['errors']==0 and
          obj['opportunities']==obj['taken']+obj['software']+obj['memo'])
    return obj
before=int(gate.read_text())
counters()
if want in (0,1) and want!=before:
    temp=md/('ab-'+os.urandom(6).hex())
    with temp.open('x') as out:
        out.write(str(want)+'\n')
    temp.replace(gate)
time.sleep(.60)
actual=int(gate.read_text())
check(want==-1 or actual==want)
# The adapter can emit at most 180000 diagnostic shape records before going quiet.
# Capture sizes, not shader identity or content. Require stationary totals in
# post-warmup crossovers. A missing file is not proof that profiling has stopped.
q=sp.run(['docker','exec',st['container'],'wc','-lc','/tmp/md-ir/shapes.log'],
         timeout=6,stdin=sp.DEVNULL,capture_output=True)
shape=None if q.returncode else list(map(int,q.stdout.split()[:2]))
print(json.dumps(dict(run=run,manifest=manifest,adapter=adapter,plugin=dll,before=before,
                      revision=actual,utc=time.time(),counters=counters(),shape=shape)))
"""

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run')
    parser.add_argument('action',choices=('a','b','read'))
    args=parser.parse_args()
    if not re.fullmatch(r'wsm-g3-v25-\d{8}-\d{6}-[a-f0-9]{6}',args.run):
        parser.error('not a v25 session')
    raw=(ROOT/'MetalD3D/build/wsm/pkg-b/manifest.json').read_bytes()
    meta=json.loads(raw)['sha256']
    values=dict(manifest=hashlib.sha256(raw).hexdigest(),dll=meta['r1/libmetald3d.so'],adapter=meta['lvp-md.so'],
                run=args.run,want={'a':0,'b':1,'read':-1}[args.action])
    code=''.join(f'{key}={value!r}\n' for key,value in values.items())
    print(json.dumps(json.loads(link.run(code+PROBE,cap=True))))

if __name__=='__main__':
    main()
