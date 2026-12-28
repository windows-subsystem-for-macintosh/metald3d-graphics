#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compile the current plugin using the private ARM64 WSL SDK staging directory."""
from pathlib import Path
import sys,hashlib,re,io,tarfile
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'g4'))
import link
root=Path(__file__).resolve().parents[3]/'MetalD3D'
path=root/'build/wsm'
dest=sys.argv[1]
assert re.fullmatch('[a-z0-9-]+[.]so',dest)
if sys.argv[2:]:
    if sys.argv[2:] not in (['batch'], ['guarded']):
        sys.exit("Expected the unmodified tree, batch or guarded")
    root=Path.home()/'wsm-g5'/sys.argv[2]
payload=path/(dest+'.tgz')
with tarfile.open(payload,'w:gz') as tar:
    for p in (root/'runtime').rglob('*'):
        if p.is_file() and not p.is_symlink() and (p.suffix in ('.hpp','.h') or p.name in ['build.sh','backend.cpp']):
            tar.add(p,arcname=str(p.relative_to(root)))
key=hashlib.sha256(payload.read_bytes()).hexdigest()[:16]
dst='md5src/plugin-'+key
link.put(payload,dst+'/src.tgz')
link.run("""import tarfile
p=safe(%r)
with tarfile.open(p/'src.tgz') as tar:tar.extractall(p,filter='data')
env=os.environ.copy()
env["DX"]=str(root/'debs/headers/usr')
r=sp.run(['bash','build.sh'],cwd=p/'runtime/wsm',env=env,capture_output=True)
print('g++ rc',r.returncode,r.stdout.decode()[:200],r.stderr.decode()[:1800])
if r.returncode:sys.exit(r.returncode)
"""%dst)
link.get(dst+'/runtime/wsm/libmetald3d.so',path/dest)
