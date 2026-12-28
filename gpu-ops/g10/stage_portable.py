# SPDX-License-Identifier: GPL-3.0-or-later
"""Place the tested, standalone ARM64 viewer in the WSM test folder only. Does not execute it."""
from interactive import HERE,link,local
import json,hashlib,zipfile
bundle=HERE.parents[1]/'wsm-logs/WSM-MateBook-G10.zip'
digest=hashlib.sha256(bundle.read_bytes()).hexdigest()
key='window-checks/client-'+digest[:16]+'.zip'
link.put(bundle,key)
out=local()+'\\G10-'+digest[:8]
payload="""import zipfile
p=Path(sp.check_output(['wslpath','-u',%r]).decode().strip())
assert p.parent.name=='WindowChecks' and p.name==%r
p.mkdir(parents=True,exist_ok=True)
assert p.resolve()==p
blob=safe(%r)
assert hashlib.sha256(blob.read_bytes()).hexdigest()==%r
receipts={}
with zipfile.ZipFile(blob) as zip:
    for n in ['Open-MateBook.cmd','Open-MateBook-Fullscreen.cmd','Check-MateBook.cmd','arm64/WSMWindow.exe','LICENSE.txt','README.md']:
        data=zip.read(n)
        dst=p/n
        assert dst.resolve()==dst
        dst.parent.mkdir(exist_ok=True)
        if not dst.exists():
            with dst.open('xb') as f:f.write(data)
        assert dst.read_bytes()==data
        receipts[n]=hashlib.sha256(data).hexdigest()
print(json.dumps(receipts))
"""%(out,out.split('\\')[-1],key,digest)
r=json.loads(link.run(payload,True))
with zipfile.ZipFile(bundle) as z:
    for name,h in r.items():assert hashlib.sha256(z.read(name)).hexdigest()==h
(HERE/'receipts/portable.json').write_text(json.dumps(r,indent=2))
print('Verified portable client %LOCALAPPDATA%\\WSM\\WindowChecks\\G10-'+digest[:8],r['arm64/WSMWindow.exe'])
