# SPDX-License-Identifier: GPL-3.0-or-later
import sys,json,re,base64,hashlib
from interactive import HERE,link,local
name=sys.argv[1]
assert re.fullmatch('mb-[a-z0-9-]+',name)
folder=HERE/'receipts'/name
folder.mkdir(exist_ok=True)
key=local()+'\\'+name
params=("path=%r\nname=%r\nimages=%r\n"%(key,name,'--images' in sys.argv))
raw=link.run(params+"""
import re
d=Path(sp.check_output(['wslpath','-u',path]).decode().strip())
assert d.parent.name=='WindowChecks' and d.name==name and d.resolve()==d
data={}
for p in sorted(d.iterdir()):
 if not p.is_file() or p.resolve()!=p or p.stat().st_size>12000000:continue
 if not (p.name in ('result.txt','witness.csv','trials.csv','heartbeat.csv','statistics.csv','frames.csv','optical.csv') or (images and re.fullmatch('[a-z0-9-]+[.]png',p.name))):continue
 b=p.read_bytes()
 data[p.name]=[hashlib.sha256(b).hexdigest(),base64.b64encode(b).decode()]
print(json.dumps(data))
""",cap=True)
for f,(h,b) in json.loads(raw).items():
 assert re.fullmatch('[a-z0-9-]+[.](csv|txt|png)',f)
 a=base64.b64decode(b,validate=True)
 assert hashlib.sha256(a).hexdigest()==h
 (folder/f).write_bytes(a)
 print(f,len(a))
print((folder/'result.txt').read_text()[-1050:])
