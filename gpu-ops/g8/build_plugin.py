#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build only this branch's renderer on the existing WSM ARM64 development target."""
import sys,hashlib,tarfile,re
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'g4'))
import link
out=HERE.parents[1]/'MetalD3D/build/wsm'
root=Path.home()/'wsm-g8/repo'
dest=sys.argv[1]
assert re.fullmatch('a[0-9]{1,3}[.]so',dest)
pack=out/(dest+'.tgz')
assert not pack.exists() and not (out/dest).exists()
with tarfile.open(pack,'x:gz') as tar:
    for p in sorted((root/'runtime').rglob('*')):
        if p.is_file() and not p.is_symlink() and (p.suffix in ('.hpp','.h') or p.name in ('build.sh','backend.cpp')):
            tar.add(p,arcname=str(p.relative_to(root)))
key=hashlib.sha256(pack.read_bytes()).hexdigest()
dst='md5src/fs-'+key[:16]
link.put(pack,dst+'/src.tgz')
link.run("""import tarfile
p=safe(%r)
assert hashlib.sha256((p/'src.tgz').read_bytes()).hexdigest()==%r
with tarfile.open(p/'src.tgz') as tar:tar.extractall(p,filter='data')
env=os.environ.copy()
env['DX']=str(root/'debs/headers/usr')
r=sp.run(['bash','build.sh'],cwd=p/'runtime/wsm',env=env,capture_output=True)
print('g++ rc',r.returncode,r.stdout.decode()[:160],r.stderr.decode()[:1800])
if r.returncode:sys.exit(r.returncode)
"""%(dst,key))
link.get(dst+'/runtime/wsm/libmetald3d.so',out/dest)
