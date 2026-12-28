#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild and reverse the intermediate alias-guard source patch, with no remote access."""
from pathlib import Path
import json,sys,subprocess as sp, tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from verify_g6 import LOG, ROOT, BANK, SOURCE, rows, read, events, record, sha, check, records, LIGHT

BRANCH="f17bd85e08f28648f376d720b7d4bf15e31f4180"
LIB=ROOT/'MetalD3D'
PATCH=Path(__file__).with_name('guarded.diff')

def sources():
    doc=read(BANK.parent/'pkg-c/manifest.json')
    stable=read(BANK/'manifest.json')
    assert doc['count']==stable['count'] and doc['pairs']==stable['pairs']
    keys=doc['sha256']
    assert keys.keys()==stable['sha256'].keys()
    changes={k for k in keys if keys[k]!=stable['sha256'][k]}
    assert changes=={'r1/libmetald3d.so'}
    for k,v in keys.items():
        f=BANK.parent/'pkg-c'/k
        assert f.resolve()==f and sha(f)==v
    assert sha(record(BANK.parent/'b8.so'))==keys['r1/libmetald3d.so']
    files=('runtime/wsm/backend.cpp','runtime/wsm/gpu.hpp','runtime/wsm/scheduling.hpp','tests/scheduling.cpp')
    def blob(ref,path):return sp.check_output(['git','show',f'{ref}:{path}'],cwd=LIB)
    with tempfile.TemporaryDirectory() as tmp:
        temp=Path(tmp)
        for name in files:
            p=temp/name
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(blob(SOURCE,name))
        sp.run(['git','apply',str(record(PATCH))],cwd=temp,check=True)
        for name in files:assert (temp/name).read_bytes()==blob(BRANCH,name)
        sp.run(['git','apply','--reverse',str(PATCH)],cwd=temp,check=True)
        for name in files:assert (temp/name).read_bytes()==blob(SOURCE,name)
    return dict(branch=BRANCH,sha256=keys['r1/libmetald3d.so'],manifest=sha(BANK.parent/'pkg-c/manifest.json'))

if __name__=="__main__":
    if not __debug__:sys.exit('Do not disable assertions')
    print(sources())
