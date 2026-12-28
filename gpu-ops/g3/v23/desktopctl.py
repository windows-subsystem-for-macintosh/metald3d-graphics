#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit checks on one verified v23 desktop via the same local HTTP endpoint as the displayed UI."""
import sys, subprocess as sp, json, re, base64, hashlib
import launch_wsl as lab

client=r"""
import json,sys,time,base64,hashlib,urllib.request as u
from pathlib import Path
root=Path('/tmp/wsm15panel')
op,params=json.load(sys.stdin)
opener=u.build_opener(u.ProxyHandler({}))
origin='http://127.0.0.1:8080'
def get(p):return opener.open(origin+p,timeout=5)
if op=='finish':
    assert root.is_dir() and not root.is_symlink()
    (root/'finish').touch()
    print(json.dumps({'action':'finish'}))
    sys.exit(0)
def status():return json.load(get('/api/status'))
s=status()
if op=='status':
    print(json.dumps(dict(panel=s,gate=json.loads((root/'gate.json').read_bytes()),last=json.loads((root/'process.jsonl').read_text().splitlines()[-1]))))
elif op=='shot':
    assert s['power'] and s['connected'] and s['aqua']=='desktop'
    r=get('/frame.jpg')
    n=int(r.headers['X-WSM-Frame'])
    img=r.read(2000000)
    print(n,hashlib.sha256(img).hexdigest(),base64.b64encode(img).decode())
elif op in ('home','goto','new','close','escape','probe','click','right','move','list','icons','back'):
    assert s['aqua']=='desktop' and s['power'] and s['connected']
    actions={'home':[(10,11)],'goto':[(10,10)],'escape':[(0,41)],'new':[(8,17)],'close':[(8,26)],
             'probe':[(0,k) for k in (26,22,16,31,36)], 'list':[(8,31)],'icons':[(8,30)],'back':[(8,47)]}
    def post(d):
        req=u.Request(origin+'/api/hid',json.dumps(d).encode(),headers={'Content-Type':'application/json','Origin':origin})
        with opener.open(req,timeout=5) as r:
            if r.status!=204:raise ValueError('input refused')
    if op in actions:
        for mod,key in actions[op]:
            post(dict(kind='chord',key=key,mods=mod))
            time.sleep(.13)
    else:
        x,y=map(int,params);assert 0<=x<1280 and 0<=y<800
        def move(kind,mask):post(dict(kind=kind,mask=mask,x=x/1280,y=y/800))
        move('motion',0)
        if op!='move':
            time.sleep(.2)
            try:move('press',1 if op=='click' else 2);time.sleep(.12)
            finally:move('release',0)
    time.sleep(.55)
    print(json.dumps(dict(action=op,before=s['frames'],after=status()['frames'],utc=time.time())))
else:raise ValueError('unsupported check')
"""
remote=r"""
from pathlib import Path
import json,subprocess as sp
assert Path.home().name.lower()=='huawei'
p=Path.home()/'wsm/logs'/runid
assert p.resolve()==p
state=json.loads((p/'status.json').read_bytes())
assert state.get('stopped')==False and state['run']==runid and state['phase']=='boot' and state['volume']=='wsm-macos-data-g3-v10'
cid=state['container']
info=json.loads(sp.check_output(['docker','inspect',cid]))[0]
assert info['State']['Running'] and info['Id']==cid and info['Name']=='/'+runid and info['Image']==state['image']
assert any(m.get('Name')==state['volume'] and m['Destination']=='/data' and m['RW'] for m in info['Mounts'])
sp.run(['docker','exec','-i',cid,'python3','-c',client],input=request.encode(),check=True,timeout=20)
"""
def main(runid,op,params):
    if not re.fullmatch('wsm-g3-v23-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}',runid):raise ValueError('invalid run id')
    folder=lab.ROOT/'wsm-logs'/runid
    if not folder.is_dir() or folder.is_symlink():raise ValueError('unrecognized run')
    checks=folder/'checks'
    checks.mkdir(mode=0o700,exist_ok=True)
    if checks.is_symlink():raise ValueError('invalid evidence directory')
    cmd=['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10',lab.REMOTE]
    if sp.check_output([*cmd,'hostname'],stdin=sp.DEVNULL,timeout=20).decode().strip().upper()!=lab.EXPECTED:
        raise ValueError('wrong host')
    request=json.dumps([op,params])
    header='runid=%r\nclient=%r\nrequest=%r\n'%(runid,client,request)
    buf=sp.check_output([*cmd,'wsl.exe','-d','Ubuntu-24.04','--','python3','-'],input=(header+remote).encode(),timeout=36)
    if op=='shot':
        name,=params
        if not re.fullmatch('[a-z0-9-]{1,50}',name):raise ValueError('invalid label')
        n,sha,enc=buf.split()
        img=base64.b64decode(enc,validate=True)
        assert img.startswith(b'\xff\xd8') and img.endswith(b'\xff\xd9') and hashlib.sha256(img).hexdigest()==sha.decode()
        path=checks/(name+'.jpg')
        path.open('xb').write(img)
        record=dict(label=name,seq=int(n),sha256=sha.decode(),length=len(path.read_bytes()))
        with (checks/'shots.jsonl').open('a') as out:print(json.dumps(record),file=out)
        print(path,record)
    else:
        r=json.loads(buf)
        if op!='status':
            with (checks/'actions.jsonl').open('a') as out:print(json.dumps(r),file=out)
        print(r)
if __name__=='__main__':main(sys.argv[1],sys.argv[2],sys.argv[3:])
