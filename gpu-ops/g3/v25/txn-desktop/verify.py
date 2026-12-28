#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild, test and reverse only the app-neutral desktop recognition change."""
from pathlib import Path
import hashlib,base64,tempfile,subprocess as sp,difflib,json,sys,shutil
D=Path(__file__).resolve().parent
T=D.parent
PY=Path('/mnt/c/Users/Administrator/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe')
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
x=D/'PRISTINE.py'
y=T/'autologin.py'
diff=D/'autologin.diff'
rb=D/'ROLLBACK.sh'
log=D/'VERIFICATION.txt'
assert sha(x)=='83498db1d9cca00fe65c6931a245082da09810a876a5e603c2c9899cf8b38899'
assert x.read_text()==(T.parent/'v24/autologin.py').read_text() and x.read_bytes()!=y.read_bytes()
with log.open('w') as file:
    def note(*s):print(*s,file=file,flush=True)
    def run(label,args,wd=T):
        q=sp.run(args,cwd=wd,timeout=40,capture_output=True)
        note(label,'cwd',wd,'cmd',args,'exit',q.returncode,'stdout',q.stdout,'stderr',q.stderr)
        print(label,q.returncode,q.stdout[:100])
        assert not q.returncode
        return q.stdout
    def probe(label,f):return run(label,[str(PY),'-B','txn-desktop/probe.py',str(f.relative_to(T))])
    note('desktop_screen(): recognize a restored foreground via two independent desktop landmarks, keeping live process checks. No login input sent by test.')
    note('Original test helper executed with WSL Python: ModuleNotFoundError: No module named PIL; exit 1. Used provisioned Windows Python with Pillow for the identical probe.')
    source=probe('BASELINE',x)
    revised=probe('MODIFIED',y)
    assert b'calculator desktop_visual False' in source and b'safari desktop_visual False' in source
    assert b'calculator desktop_visual True' in revised and b'safari desktop_visual True' in revised
    assert b'pointer desktop_visual False' in source and b'pointer desktop_visual True' in revised
    assert source.splitlines()[3:]==revised.splitlines()[3:]
    diff.write_bytes(b''.join(difflib.diff_bytes(difflib.unified_diff,x.read_bytes().splitlines(True),y.read_bytes().splitlines(True),b'a/autologin.py',b'b/autologin.py')))
    rb.write_bytes(b'#!/bin/sh\nset -eu\n[ "$#" = 1 ] && [ -f "$1" ] && [ ! -L "$1" ] || exit 2\nbase64 -d > "$1" <<\'ORIGINAL\'\n'+base64.encodebytes(x.read_bytes())+b'ORIGINAL\n')
    rb.chmod(0o755)
    with tempfile.TemporaryDirectory(dir=D) as folder:
        dest=Path(folder)/'autologin.py'
        shutil.copyfile(y,dest)
        run('RESTORE',[str(rb),str(dest)])
        assert sha(dest)==sha(x)
        note('restored hash',sha(dest))
        assert source==probe('ROLLBACK',dest)
        run('REAPPLY',['git','apply',str(diff)],folder)
        assert sha(dest)==sha(y)
        note('reconstructed hash',sha(dest))
    for p in [x,y,diff,rb,D/'probe.py',T.parent/'v24/autologin.py']:
        note('file',p,sha(p))
    for n in sys.argv[1:]:
        p=T.parents[2]/'wsm-logs'/n
        assert p.resolve()==p and p.parent.name=='wsm-logs'
        st=json.loads((p/'status.json').read_bytes())
        assert st['run']==n and st['stopped'] and st['after_verified']
        note('fixture session',n,{k:st.get(k) for k in ('exit','desktop','finder_samples','dock_samples','stopped','login_attempts','after_verified')})
        for f in [p/'status.json',p/'panel/gate.json',p/'panel/desktop.jpg',p/'browser/diagnostic-ready.jpg']:
            if f.is_file():note(f.name,sha(f))
for f in [y,diff,log,rb]:print('D:/WSM/'+str(f.relative_to(T.parents[2])),sha(f))
