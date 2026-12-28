#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Retrieve the local-only Mesa compiler cache from the current test run. Keep outside all git trees."""
from pathlib import Path
import base64, re, io, sys, hashlib, tarfile
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'g4'))
import link
run,label,limit=sys.argv[1],sys.argv[2],int(sys.argv[3])
assert re.fullmatch('wsm-g3-v25-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}',run)
assert re.fullmatch('[a-z0-9-]{1,32}',label) and 1<=limit<=5000000
source="""
import sys,tarfile,io,re
from pathlib import Path
d=Path('/tmp/md-ir')
with tarfile.open(mode='w|gz',fileobj=sys.stdout.buffer) as ar:
 cap=0
 for f in sorted(d.iterdir()):
  if f.is_symlink() or not f.is_file():continue
  if not (f.name=='shapes.log' or (re.fullmatch('[0-9a-f]{64}[.]nir',f.name) and 0<f.stat().st_size<=limit)): continue
  data=f.read_bytes()
  if f.name=='shapes.log':data=data[-12000000:]
  cap+=len(data)
  if cap>90000000:raise ValueError()
  h=tarfile.TarInfo(f.name)
  h.size=len(data);h.mode=0o600
  ar.addfile(h,io.BytesIO(data))
"""
payload="""r=root.parent/'logs'/run
st=json.loads((r/'status.json').read_bytes())
assert st['renderer'] in ('inspect','verify','hardware','training') and not st['stopped'] and st['run']==run
cid=st['container']
assert json.loads(sp.check_output(['docker','inspect',cid]))[0]['Name']=='/'+run
raw=sp.check_output(['docker','exec','-i',cid,'python3','-'],input=program.encode(),timeout=80)
print(hashlib.sha256(raw).hexdigest(),base64.b64encode(raw).decode())
"""
raw=link.run('run=%r\nprogram=%r\n'%(run,'limit=%d\n'%limit+source)+payload,True)
h,enc=raw.strip().split()
data=base64.b64decode(enc,validate=True)
assert hashlib.sha256(data).hexdigest()==h.decode()
f=Path.home()/'wsm-g5/profiles'/label
f.mkdir(parents=True,exist_ok=True,mode=0o700)
with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as ar:
 for item in ar:
  assert re.fullmatch('(?:shapes[.]log|[a-f0-9]{64}[.]nir)',item.name) and item.isfile()
  ar.extract(item,f,filter='data')
print(f,len(list(f.glob('*.nir'))),(f/'shapes.log').stat().st_size, h.decode())
