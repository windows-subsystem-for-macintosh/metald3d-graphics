#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""A matched offline driver/refresh validation with a disposable rollback target."""
from pathlib import Path
import base64,hashlib,difflib,subprocess as sp,tempfile,sys,shutil
D=Path(__file__).resolve().parent
ROOT=D.parents[2]
X=ROOT/'gpu-ops/g3/v25/start_desktop.py'
Y=ROOT/'gpu-ops/g3/v26/start_desktop.py'
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
assert sha(X)=='4ac7fe4864ad66fbda0d71cdf1b1ea568ed9bafe42246db303942f1b1c0dc052'
DIFF=D/'start_desktop.diff'
ROLL=D/'ROLLBACK.sh'
LOG=D/'VERIFICATION.txt'
opts='--renderer hardware --scanout adreno --preset compact --hz 120 --check'.split()
with LOG.open('w') as out:
    def note(*x):print(*x,file=out,flush=True)
    def run(label,argv,cwd,rc=0):
        p=sp.run(argv,cwd=cwd,stdin=sp.DEVNULL,capture_output=True,timeout=85)
        note(label,'cmd',argv,'cwd',cwd,'exit',p.returncode,'stdout',p.stdout,'stderr',p.stderr)
        print(label,p.returncode,(p.stdout or p.stderr).strip().splitlines()[-1:])
        if p.returncode!=rc:raise RuntimeError('unexpected return code')
        return p
    def probe(label,path,rc):
        return run(label,[sys.executable,'-B',path.name,*opts],path.parent,rc)
    note('Modified parser start_desktop.py: --hz accepted 90/120; --schedule and --experiment. The kernel maximum is set by a separate source patch, not by the parser test.')
    note('Original source',X,sha(X),'Modified source',Y,sha(Y))
    b=probe('BASELINE',X,2)
    assert b'invalid choice: 120' in b.stderr
    m=probe('MODIFIED',Y,0)
    assert b'Offline patch and package checks passed.' in m.stdout and b'refresh cap: 120' in m.stdout
    DIFF.write_bytes(b''.join(difflib.diff_bytes(difflib.unified_diff,X.read_bytes().splitlines(True),Y.read_bytes().splitlines(True),b'a/start_desktop.py',b'b/start_desktop.py')))
    ROLL.write_bytes(b'#!/bin/sh\n# SPDX-License-Identifier: GPL-3.0-or-later\nset -eu\n[ "$#" = 1 ] && [ -f "$1" ] && [ ! -L "$1" ] || exit 2\nbase64 -d > "$1" <<\'BASELINE\'\n'+base64.encodebytes(X.read_bytes())+b'BASELINE\n')
    ROLL.chmod(0o755)
    with tempfile.TemporaryDirectory(dir=D) as tmp:
        t=Path(tmp)/Y.name
        for f in ('launch_wsl.py','desktopctl.py'):
            shutil.copyfile(X.with_name(f),t.parent/f)
        shutil.copyfile(Y,t)
        run('RESTORE',[str(ROLL),str(t)],D)
        assert sha(t)==sha(X)
        r=probe('ROLLBACK',t,2)
        assert r.stderr==b.stderr and r.stdout==b.stdout
        note('Restored SHA256',sha(t))
        run('REAPPLY',['git','apply',str(DIFF)],t.parent)
        assert sha(t)==sha(Y)
        note('Reconstruction SHA256',sha(t))
    header=ROOT/'ref/idroid-head/kernel/hostlink.h'
    with tempfile.TemporaryDirectory(dir=D) as tmp:
        q=Path(tmp)/'kernel/hostlink.h';q.parent.mkdir();shutil.copyfile(header,q)
        run('APPLY_KERNEL',['git','apply',str(Y.with_name('refresh.patch'))],q.parents[1])
        assert b'kMaxFps = 120;' in q.read_bytes()
        assert header.read_bytes().replace(b'kMaxFps = 60;',b'kMaxFps = 120;')==q.read_bytes()
        note('Kernel source hash before,after',sha(header),sha(q))
    for f in (X,Y,DIFF,ROLL,ROOT/'WSM-MetalD3D-Fast.cmd',ROOT/'WSM-MetalD3D.cmd',
              Y.with_name('runner.py'),Y.with_name('launch_wsl.py'),Y.with_name('stage.py'),
              Y.with_name('refresh.patch'),D.parent/'build/lvp-perf.so',D.parent/'build/lvp-trace.so'):
        note('file',f,sha(f))
    for item in sys.argv[1:]:
        folder=ROOT/'wsm-logs'/item
        assert folder.resolve()==folder and folder.parent==ROOT/'wsm-logs'
        for f in (folder/'status.json',folder/'render.log',folder/'continuity.json',*folder.glob('*-verified.json')):
            if f.is_file():note('Hardware evidence',f,sha(f))
for f in (Y,DIFF,LOG,ROLL):
    print('D:/WSM/'+str(f.relative_to(ROOT)),sha(f))
