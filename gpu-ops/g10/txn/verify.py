#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reopen both launcher paths; roll back only a disposable file beside them."""
from pathlib import Path
import base64, difflib,hashlib,subprocess as sp,tempfile,shutil,sys,os
D=Path(__file__).resolve().parent
ROOT=D.parents[2]
X=ROOT/'WSM-MetalD3D-Window.cmd'
Y=ROOT/'WSM-MateBook-120.cmd'
DIFF=D/'matebook.diff'
ROLL=D/'ROLLBACK.sh'
LOG=D/'VERIFICATION.txt'
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
with LOG.open('w',encoding='utf8') as log:
    def note(*xs):print(*xs,file=log,flush=True)
    def run(label,argv,cwd):
        q=sp.run(argv,cwd=cwd,stdin=sp.DEVNULL,capture_output=True,timeout=120)
        note(label,'cwd',cwd,'cmd',argv,'exit',q.returncode,'stdout',q.stdout,'stderr',q.stderr)
        print(label,q.returncode,(q.stdout or q.stderr).strip().splitlines()[-1:])
        assert q.returncode==0
        return q.stdout
    def probe(label,f):
        return run(label,['/mnt/c/Windows/System32/cmd.exe','/d','/c',f.name,'--check'],ROOT)
    note('G10 host launcher directly starts the native server with --hz 120 and no x64 viewer. This script checks the launcher separately from the ARM64 physical window trials.')
    before=sha(X)
    note('before',X,before,'after',Y,sha(Y))
    base=probe('BASELINE',X)
    assert b'Offline patch and package checks passed' in base and b'refresh cap: 60' in base and b'PASS Present=4' in base
    native=probe('MODIFIED',Y)
    assert b'Offline patch and package checks passed' in native and b'PASS Present=' not in native and b'refresh cap: 120' in native
    DIFF.write_bytes(b''.join(difflib.diff_bytes(difflib.unified_diff,X.read_bytes().splitlines(True),Y.read_bytes().splitlines(True),b'a/window.cmd',b'b/window.cmd')))
    ROLL.write_bytes(b'#!/bin/sh\n# SPDX-License-Identifier: GPL-3.0-or-later\nset -eu\n[ "$#" = 1 ] && [ -f "$1" ] && [ ! -L "$1" ] || exit 2\nbase64 -d > "$1" <<\'BASELINE\'\n'+base64.encodebytes(X.read_bytes())+b'BASELINE\n')
    ROLL.chmod(0o755)
    with tempfile.NamedTemporaryFile(dir=ROOT,suffix='.cmd',prefix='wsmcheck-') as temp:
        working=Path(temp.name);shutil.copyfile(Y,working)
        run('RESTORE',[str(ROLL),str(working)],D)
        assert sha(working)==before
        note('restored',sha(working))
        assert probe('ROLLBACK',working)==base
    with tempfile.TemporaryDirectory() as tmp:
        probeFile=Path(tmp)/'window.cmd'
        shutil.copyfile(X,probeFile)
        run('REAPPLY',['git','apply','--whitespace=nowarn',str(DIFF)],tmp)
        assert probeFile.read_bytes()==Y.read_bytes()
        note('reconstructed',sha(probeFile))
    assert sha(X)==before
    for p in [Y,DIFF,ROLL,*sorted((D.parent/'window').glob('*')),D.parent/'metrics.py',D.parent/'test_wheel.cpp',D.parent/'build/arm64/WSMDisplay.exe',
              D.parent/'build.ps1',D.parent/'build/x64/WSMWindow.exe',D.parent/'build/arm64/WSMWindow.exe',
              *sorted((D.parent/'receipts').glob('*'))]:
        if p.is_file():note('confirmed',p,sha(p))
for p in (Y,DIFF,LOG,ROLL):
    print('D:/WSM/'+str(p.relative_to(ROOT)),sha(p))
