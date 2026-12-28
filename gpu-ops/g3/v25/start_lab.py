#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import sys, re, subprocess as sp, base64
import launch_wsl as lab
def start(run,mode='web'):
    if mode not in ('gl','web','scene'):raise ValueError('mode')
    if not re.fullmatch(r'wsm-g3-v25-\d{8}-\d{6}-[a-f0-9]{6}',run):raise ValueError('session')
    cmd=['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10',lab.REMOTE]
    if sp.check_output([*cmd,'hostname'],stdin=sp.DEVNULL,timeout=15).decode().strip().upper()!=lab.EXPECTED:
        raise RuntimeError('host')
    page=Path(__file__).with_name({'web':'lab_page.py','gl':'lab_gl.py','scene':'lab_scene.py'}[mode]).read_bytes()
    code="""from pathlib import Path
import json, subprocess as sp,base64,time
p=Path.home()/'wsm/logs'/run
assert p.resolve()==p and p.is_dir()
st=json.loads((p/'status.json').read_bytes())
cid=st['container']
info=json.loads(sp.check_output(['docker','inspect',cid]))[0]
assert st['volume']=='wsm-macos-data-g3-v10' and st['stopped']==False and st['run']==run and info['State']['Running'] and info['Id']==cid and info['Name']=='/'+run and info['Image']==st['image']
cmd=['docker','exec','-d',cid,'python3','-c',base64.b64decode(payload).decode()]
sp.run(cmd,check=True,stdout=sp.DEVNULL)
time.sleep(.45)
sp.run(['docker','exec',cid,'python3','-c',"import urllib.request as u; data=u.urlopen('http://127.0.0.1:8787/',timeout=4).read();assert b'Compositing field notes' in data;print('lab ready',len(data))"],check=True)
"""
    if mode=='scene':code=code.replace('8787','8789').replace('Compositing field notes','Light field')
    if mode=='gl':code=code.replace('8787','8788').replace('Compositing field notes','WSM / GPU workload')
    sp.run([*cmd,'wsl.exe','-d','Ubuntu-24.04','--','python3','-'],input=("run=%r\npayload=%r\n"%(run,base64.b64encode(page))+code).encode(),check=True)
if __name__=='__main__':start(*sys.argv[1:])
