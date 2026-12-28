#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit, digest checked transport to the project's private WSL build directory."""
import base64,hashlib,json,subprocess as sp,sys,os,shlex,re
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'g3/v22'))
from launch_wsl import REMOTE, EXPECTED
SSH=['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=12','-o','ServerAliveInterval=10','-o','ServerAliveCountMax=4',REMOTE]
def run(code,cap=False):
    if sp.check_output([*SSH,'hostname'],stdin=sp.DEVNULL,timeout=20).decode().strip().upper()!=EXPECTED:raise ValueError('host mismatch')
    start="""import base64,hashlib,json,os,subprocess as sp,sys
from pathlib import Path
root=Path.home()/'wsm/g4'
assert Path.home().name=='huawei' and root.resolve()==root and root.is_dir()
os.umask(0o077)
os.chdir(root)
def safe(s):
 p=Path(s)
 assert not p.is_absolute() and p.resolve().is_relative_to(root) and not p.is_symlink()
 return p
"""
    r=sp.run([*SSH,'wsl.exe','-d','Ubuntu-24.04','--','python3','-'],input=(start+code).encode(),stdout=sp.PIPE if cap else None)
    if r.returncode:raise SystemExit(r.returncode)
    return r.stdout
def get(remote,dst):
    b=run("data=safe(%r).read_bytes()\nprint(hashlib.sha256(data).hexdigest(),base64.b64encode(data).decode())"%remote,True)
    h,raw=b.strip().split(b' ',1)
    raw=base64.b64decode(raw,validate=True)
    if hashlib.sha256(raw).hexdigest().encode()!=h:raise ValueError('digest')
    out=Path(dst)
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_bytes(raw)
    print(out,len(raw),h.decode())
def put(src,dst):
    b=Path(src).read_bytes()
    run('''p=safe(%r)
p.parent.mkdir(exist_ok=True,parents=True)
data=base64.b64decode(%r,validate=True)
assert hashlib.sha256(data).hexdigest()==%r
temp=p.with_name(p.name+'.part-'+os.urandom(4).hex())
temp.write_bytes(data);temp.replace(p)
print(p,len(data),hashlib.sha256(p.read_bytes()).hexdigest())'''%(dst,base64.b64encode(b),hashlib.sha256(b).hexdigest()))
if __name__=='__main__':
    if sys.argv[1]=='get':get(*sys.argv[2:])
    elif sys.argv[1]=='put':put(*sys.argv[2:])
    elif sys.argv[1]=='bash':run("sys.exit(sp.call(['bash','-c',%r]))"%sys.stdin.read())
