# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import hashlib as h,subprocess as sp,shutil,difflib,base64,tempfile,os
D=Path(__file__).resolve().parent
g=D.parents[1]; os.chdir(g/'v15')
sha=lambda p:h.sha256(p.read_bytes()).hexdigest()
log=(D/'VERIFICATION.txt').open('w')
def note(*x): print(*x,file=log,flush=True)
def run(label,*args,expect=0,cwd=None):
 r=sp.run(args,capture_output=True,cwd=cwd)
 note(label,args,r.returncode,'stdout',r.stdout,'stderr',r.stderr)
 print(label,r.returncode,r.stdout[:110])
 assert r.returncode==expect
 return r
a=Path('launch.py');b=Path('launch_wsl.py');d=Path('txn-lf')
note('v15 bundle EOL; WSL cwd',Path.cwd())
for f in [a,b,d/'launch.diff',d/'ROLLBACK.sh',d/'VERIFICATION.txt']:note(f.resolve(),sha(f))
run('BASELINE','python3',str(a),'check',expect=1)
run('MODIFIED','python3',str(b),'check')
with tempfile.NamedTemporaryFile(dir='.',suffix='.py') as tmp:
 c=Path(tmp.name)
 shutil.copyfile(b,c)
 run('restore',str(d/'ROLLBACK.sh'),str(c))
 assert sha(a)==sha(c)
 note('restored',sha(c))
 run('ROLLBACK','python3',str(c),'check',expect=1)
x=g/'v22/runner.py';y=g/'v24/runner.py'
note('boot(): WSM_SCANOUT, WSM_XFER, LP_NUM_THREADS, IDROID_REFRESH; dry-run uses boot with stubbed Docker & fresh fixture; stop before create')
for f in (x,y): note(f,sha(f))
code="""import sys,types,runpy,tempfile,pathlib,os
os.environ.update(WSM_SCANOUT="adreno",WSM_XFER="ring",LP_NUM_THREADS="6",WSM_HZ="24")
sys.modules['cache']=types.SimpleNamespace(seed=lambda *args:None)
p=pathlib.Path(sys.argv[1]);sys.path.insert(0,str(p.parent))
old=types.SimpleNamespace(require=lambda ok,msg: None if ok else sys.exit(2),ENV=[],COPY="fixture",check_idle=lambda v:None,helper=lambda *a:{"isolated":True},mounted=lambda *v:[])
sys.modules['baseline']=old
boot=runpy.run_path(str(p))['boot']
def docker(cmd,*args):
 if cmd=='volume':return 'wsm-macos-data'
 assert cmd=='create'
 print([v for v in args if v.startswith(('WSM_', 'IDROID_REFRESH=', 'LP_NUM_THREADS='))])
 flags=next(x for x in args if x.startswith("IDROID_ARGS="))
 print("ring="+str(int("--panel-socket /tmp/wsm24.sock" in flags)))
 assert any('ocsp-shadow'  in s and 'trustd/private/' in s for s in args)
 print('ephemeral shadow bind requested')
 sys.exit(0)
old.docker=docker
boot.__globals__.update(idle=lambda:None,archive=lambda *a:None,subprocess=types.SimpleNamespace(check_output=lambda *a,**k:b'mock'))
with tempfile.TemporaryDirectory() as t:
 root=pathlib.Path(t);(root/'shadow.py').touch()
 boot(root,'fixture',[],{})
sys.exit(3)"""
def probe(label,p):return run(label,'python3','-B','-c',code,str(p)).stdout
orig=x.read_bytes(); mod=y.read_bytes()
out=probe('BASELINE-SCANOUT',x)
diff=D/'runner.diff'
diff.write_bytes(b''.join(difflib.diff_bytes(difflib.unified_diff,orig.splitlines(True),mod.splitlines(True),b'a/runner.py',b'b/runner.py')))
rb=D/'ROLLBACK.sh'
rb.write_text('#!/bin/sh\nset -eu\n[ "$#" = 1 ] && [ -f "$1" ] || exit 2\nbase64 -d > "$1" <<\'DATA\'\n'+base64.encodebytes(orig).decode()+'DATA\n')
rb.chmod(0o755)
assert b'ring=1' in probe('MODIFIED-SCANOUT',y)
with tempfile.NamedTemporaryFile(dir=y.parent,suffix='.py') as tmp:
 c=Path(tmp.name);shutil.copyfile(y,c)
 run('restore-SCANOUT',str(rb),str(c))
 assert sha(x)==sha(c)
 note('restored',sha(c))
 assert b'ring=0' in out and probe('ROLLBACK-SCANOUT',c)==out
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp)/'runner.py';p.write_bytes(orig)
 run('reapply','git','apply',str(diff),cwd=tmp)
 assert p.read_bytes()==y.read_bytes()
for f in (y,diff,rb,y.parent/'panel_accel.py',y.parent/'native.patch',y.parent/'frames/panel_capture.py',y.parent/'launch_wsl.py',y.parent/'viewer.py',g.parent/'g4/ring/libwsm_panel.so',g.parent/'g4/ring/panel.dxil'):note(f,sha(f))
log.close()
print(D,sha(D/'VERIFICATION.txt'))
