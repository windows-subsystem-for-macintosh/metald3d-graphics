# SPDX-License-Identifier: GPL-3.0-or-later
from link import *
runid=sys.argv[1]
assert re.fullmatch(r'wsm-g3-v[0-9]{2}-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}',runid)
for fn in sys.argv[2:]:
 assert re.fullmatch('[a-z0-9-]+[.](csv|log|jsonl|json|txt)',fn)
 data=run('''p=root.parent/'logs'/%r/%r
assert p.resolve()==p and p.stat().st_size<100<<20
b=p.read_bytes()
print(hashlib.sha256(b).hexdigest(),base64.b64encode(b).decode())'''%(runid,fn),True)
 h,raw=data.strip().split(b' ',1) if b' ' in data.strip() else (data.strip(),b'')
 raw=base64.b64decode(raw,validate=True)
 assert hashlib.sha256(raw).hexdigest().encode()==h
 p=Path('../../wsm-logs')/runid/'bench'/fn
 p.parent.mkdir(parents=True,exist_ok=True)
 p.write_bytes(raw);print(p,len(raw))
