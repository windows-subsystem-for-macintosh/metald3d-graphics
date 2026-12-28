#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bound SSH/docker-exec access to the running, isolated test container. No TCP input listener."""
import sys,subprocess as sp,base64,json,re,hashlib
from pathlib import Path
import launch_wsl as l
def run(runid,op,args):
    assert re.fullmatch(r'wsm-g3-v\d{2}-\d{8}-\d{6}-[0-9a-f]{6}',runid)
    folder=l.ROOT/'wsm-logs'/runid
    assert folder.is_dir() and not folder.is_symlink()
    cmd=['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10',l.REMOTE]
    assert sp.check_output([*cmd,'hostname'],stdin=sp.DEVNULL,timeout=20).decode().strip().upper()==l.EXPECTED
    req={'op':op,'args':args}
    if op=='signin':
        assert args==['--observed-test-login']
        req['fixture']=re.search(r'sign in as \x60darwin\x60 with the password \x60([a-z]{6})\x60', (l.REF/'README.md').read_text()).group(1)
    code="""from pathlib import Path
import subprocess as sp,json,os,sys
assert Path.home().name.lower()=='huawei'
p=Path.home()/'wsm/logs'/runid
assert p.resolve()==p
st=json.loads((p/'status.json').read_bytes())
assert st['phase']=='boot' and st['stopped'] is False and st['run']==runid and st['volume']=='wsm-macos-data-g3-v10'
cid=st['container']
info=json.loads(sp.check_output(['docker','inspect',cid]))[0]
assert info['Name']=='/'+runid and info['Id']==cid and info['Image']==st['image'] and info['State']['Running']
assert any(m.get('Name')==st['volume'] and m['Destination']=='/data' and m['RW'] for m in info['Mounts'])
if op=='attach':
 sp.run(['docker','exec','-d',cid,'python3','-c',bridge],check=True)
 print('bridge started')
else:
 sp.run(['docker','exec','-i',cid,'python3','-c',client],input=request.encode(),check=True)
"""
    client="""import urllib.request as u,base64,json,sys,socket,time,hashlib
from pathlib import Path
req=sys.stdin.buffer.read()
op=json.loads(req)['op']
root=Path('/tmp/wsm15panel')
if op=='shot':
 opener=u.build_opener(u.ProxyHandler({}))
 data=json.load(opener.open('http://127.0.0.1:8080/api/status',timeout=4))
 assert data['power'] and data['connected']
 r=opener.open('http://127.0.0.1:8080/frame.jpg',timeout=5)
 jpg=r.read(2000000)
 print(int(r.headers['X-WSM-Frame']),hashlib.sha256(jpg).hexdigest(),base64.b64encode(jpg).decode())
elif op=='ps':
 print((root/'process.jsonl').read_text().splitlines()[-1])
elif op=='finish' and not (root/'aqua.sock').exists():
 (root/'finish').touch();print('finishing')
else:
 with socket.socket(socket.AF_UNIX) as s:
  s.settimeout(10);s.connect(str(root/'aqua.sock'));s.sendall(req+b'\\n')
  print(s.makefile('r').read())
"""
    hdr='runid=%r\nop=%r\nbridge=%r\nclient=%r\nrequest=%r\n'%(runid,op,(l.HERE/'hid_mac.py').read_text() if op=='attach' else '',client,json.dumps(req))
    data=sp.check_output([*cmd,'wsl.exe','-d','Ubuntu-24.04','--','python3','-'],input=(hdr+code).encode(),timeout=40)
    if op!='shot':
        print(data.decode().strip())
        return
    name,=args
    assert re.fullmatch('[a-z0-9-]{1,50}',name)
    seq,sha,enc=data.strip().split()
    img=base64.b64decode(enc,validate=True)
    assert img.startswith(b'\xff\xd8') and img.endswith(b'\xff\xd9') and hashlib.sha256(img).hexdigest()==sha.decode()
    dest=folder/'checks'; dest.mkdir(exist_ok=True)
    out=dest/(name+'.jpg')
    out.open('xb').write(img)
    record={'label':name,'seq':int(seq),'sha256':sha.decode(),'length':len(out.read_bytes())}
    with (dest/'shots.jsonl').open('a') as f:print(json.dumps(record),file=f)
    print(out,record)
if __name__=='__main__':run(sys.argv[1],sys.argv[2],sys.argv[3:])
