#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconstruct and test only the WSM launcher copy; attach separately captured real-device outcomes."""
from pathlib import Path
import hashlib, subprocess as sp, tempfile, base64, difflib, shutil, json, sys
D=Path(__file__).resolve().parent
NEW=D.parent
OLD=NEW.parent/'v24'
ROOT=NEW.parents[2]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(OLD/'runner.py')=='0f435e0e88474d185d4e6e4aafcaf4684633d74f81015df4e918243577845f6d'
X,Y=OLD/'runner.py',NEW/'runner.py'
raw,now=X.read_bytes(),Y.read_bytes()
log=(D/'VERIFICATION.txt').open('w',encoding='utf8')
def note(*x):print(*x,file=log,flush=True)
def run(name,args,cwd):
    q=sp.run(args,cwd=cwd,capture_output=True,check=False,timeout=80)
    note(name,'cwd',cwd,'command',args,'exit',q.returncode,'stdout',q.stdout,'stderr',q.stderr)
    print(name,q.returncode,q.stdout[:185])
    assert q.returncode==0
    return q.stdout
# Probe the actual environment array built by boot(), with no account or network access.
code=r'''
import sys, os, types, runpy, pathlib, tempfile
p=pathlib.Path(sys.argv[1])
sys.path.insert(0,str(p.parent))
os.environ.update(WSM_RENDERER="adaptive",WSM_SCANOUT="legacy",WSM_XFER="ring",LP_NUM_THREADS="6",WSM_HZ="24")
sys.modules["cache"]=types.SimpleNamespace(seed=lambda *x:None)
old=types.SimpleNamespace(require=lambda b,msg:None if b else sys.exit(2),ENV=[],COPY="fixture",check_idle=lambda *a:None,helper=lambda *a:{"isolated":True},mounted=lambda *a:[])
sys.modules["baseline"]=old
boot=runpy.run_path(str(p))["boot"]
def docker(cmd,*args):
    if cmd=="volume":return "wsm-macos-data"
    if cmd!="create":raise AssertionError("no real container operations")
    values=dict(x.split("=",1) for x in args if x.startswith(("WSM_", "LP_NUM_THREADS=", "IDROID_REFRESH=")))
    print("renderer",values.get("WSM_RENDERER","absent"),"scanout",values["WSM_SCANOUT"],"gpu-front",values["WSM_GPU"],"workers",values["LP_NUM_THREADS"],"cap",values["IDROID_REFRESH"])
    assert any("ocsp-shadow" in x and "trustd/private/" in x for x in args)
    print("test volume guard and temporary shadow retained")
    sys.exit(0)
old.docker=docker
boot.__globals__.update(idle=lambda:None,archive=lambda *a:None,subprocess=types.SimpleNamespace(check_output=lambda *a,**k:b"fixture"))
with tempfile.TemporaryDirectory() as directory:
    path=pathlib.Path(directory);(path/"shadow.py").touch()
    boot(path,"test-image",[],{})
sys.exit(3)
'''
note('Symbol runner.py: build()/boot()/main(). New WSM_RENDERER field, D3D mount and workload verification.')
note('Below: dry-run Docker argument check only. See DEVICE appendix for guest shader tests.')
note('Original',X,sha(X),'Modified',Y,sha(Y))
def probe(tag,path):return run(tag,[sys.executable,'-B','-c',code,str(path)],NEW)
before=probe('BASELINE',X)
assert b'renderer absent' in before
new=probe('MODIFIED',Y)
assert b'renderer adaptive' in new
diff=D/'runner.diff'
diff.write_bytes(b''.join(difflib.diff_bytes(difflib.unified_diff,raw.splitlines(True),now.splitlines(True),b'a/runner.py',b'b/runner.py')))
rb=D/'ROLLBACK.sh'
rb.write_bytes(b'#!/bin/sh\n# SPDX-License-Identifier: GPL-3.0-or-later\nset -eu\n[ "$#" = 1 ] && [ -f "$1" ] && [ ! -L "$1" ] || exit 2\nbase64 -d > "$1" <<\'BASELINE\'\n'+base64.encodebytes(raw)+b'BASELINE\n')
rb.chmod(0o755)
with tempfile.NamedTemporaryFile(dir=NEW,suffix='.py') as temp:
    copy=Path(temp.name)
    shutil.copyfile(Y,copy)
    run("RESTORE",[str(rb),str(copy)],NEW)
    assert sha(copy)==sha(X)
    note('Restored bytes equal original',sha(copy))
    assert probe("ROLLBACK",copy)==before
with tempfile.TemporaryDirectory() as tmp:
    target=Path(tmp)/'runner.py'
    target.write_bytes(raw)
    run('REAPPLY',['git','apply',str(diff)],tmp)
    assert target.read_bytes()==now==Y.read_bytes()
    note('Patch reconstructed modified bytes',sha(target))
for p in [Y,diff,rb,NEW/'render.py',NEW/'stage.py',NEW/'viewer.py',NEW/'launch_wsl.py',NEW/'start_desktop.py',NEW/'cache.py',ROOT/'WSM-MetalD3D.cmd',ROOT/'MetalD3D/build/wsm/CURRENT']:
    note('File',p,sha(p))
for f in [OLD/'runner.py',*(OLD/'txn-gpu'/x for x in ('runner.diff','VERIFICATION.txt','ROLLBACK.sh'))]:
    note('Unchanged previous roles',f,sha(f))
note('BASELINE package: python3 -B launch_wsl.py check',OLD,(D/'baseline-check.rc').read_bytes(),'stdout',(D/'baseline-check.txt').read_bytes(),'stderr',(D/'baseline-check.err').read_bytes())
for item in ('RELEASE-CHECKS.txt','WORKLOG.md'):
    path=D/item
    if path.is_file():note('Additional checks',path,sha(path),path.read_bytes())
for item in [NEW/'bench_release.cjs',NEW/'switch_release.py',NEW/'test_metal.py',NEW/'verify_g6.py',
             ROOT/'MetalD3D/build/wsm/pkg-b/manifest.json',ROOT/'wsm-logs/MetalD3D-WSM.bundle',
             ROOT/'wsm-logs/MetalD3D-G6-evidence.json']:
    if item.is_file():note('Supplement',item,sha(item))
for name in ('PRISTINE.py','autologin.diff','VERIFICATION.txt','ROLLBACK.sh','WORKLOG.md','LAUNCHER.txt','RELEASE-CHECKS.txt'):
    p=NEW/'txn-desktop'/name
    if p.is_file():note('Supplement desktop readiness',p,sha(p))
for p in (NEW/'autologin.py', D/'compact.diff', NEW/'verify_compact.py', ROOT/'wsm-logs/MetalD3D-Compact-evidence.json', ROOT/'MetalD3D/build/wsm/pkg-d/manifest.json'):
    if p.is_file():note('Compact integration',p,sha(p))
note('DEVICE: physical tests are from independent sessions, not the dry-run above.')
for runid in sys.argv[1:]:
    folder=ROOT/'wsm-logs'/runid
    assert folder.resolve()==folder and folder.parent==ROOT/'wsm-logs'
    status=json.loads((folder/'status.json').read_bytes())
    assert status['run']==runid and status['exit']==0 and status['after_verified'] and status['stopped']
    note('Confirmed stopped and after_verified',runid)
    for p in sorted([*folder.glob('*-result.json'),*folder.glob('*-control.jsonl')]):
        note('Visible frames & control',p,sha(p))
    for name in ('status.json','panel/metal-state.json','continuity.json','drag-quad-result.json','web-quad-result.json','field-quad-result.json','panel/webgl.jsonl','panel/scene.jsonl','live-compiler.jsonl','render.log'):
        p=folder/name
        if p.is_file():
            note('Evidence',p,sha(p))
            if name.endswith('.json') and name not in ('status.json','continuity.json'):note(p.read_bytes())
            if name=='render.log':
                rows=[v for v in p.read_bytes().splitlines() if b'md3d stat ' in v]
                if rows:note('last observed renderer snapshot',rows[-1])
log.close()
for p in [Y,diff,D/'VERIFICATION.txt',rb]:
    print('D:/WSM/'+str(p.relative_to(ROOT)),sha(p))
