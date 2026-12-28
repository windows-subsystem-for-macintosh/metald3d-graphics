#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Create isolated runner next to 25. Does not alter the old image, checkout or launch path."""
import hashlib, shutil, difflib
from pathlib import Path
D=Path(__file__).resolve().parent
OLD=D.parent/'g3/v25'
NEW=OLD.parent/'v26'
NEW.mkdir()
for f in OLD.rglob('*'):
    rel=f.relative_to(OLD)
    if any(s.startswith('txn-') for s in rel.parts) or not f.is_file() or f.is_symlink():continue
    if f.suffix not in ('.py','.patch','.cpp','.h','.cjs'):continue
    if f.name in ('verify_g5.py','report_g5.py','verify_g6.py','report_g6.py','verify_compact.py','report_compact.py','profile_ir.py','switch_release.py','deploy_md.py','bench_release.cjs','build_gpu.py'):continue
    out=NEW/rel;out.parent.mkdir(parents=True,exist_ok=True)
    if f.name in ('runner.py','launch_wsl.py','start_desktop.py','desktopctl.py','start_lab.py','cache.py','measure.py') or f.suffix=='.cjs':
        s=f.read_text().replace('v25','v26').replace('WSM25','WSM26')
        out.write_text(s)
    else:shutil.copyfile(f,out)
def rep(name,a,b):
    f=NEW/name;s=f.read_text()
    assert s.count(a)==1,(a,s.count(a))
    f.write_text(s.replace(a,b))
h=NEW.parents[2]/'ref/idroid-head/kernel/hostlink.h'
a=h.read_bytes()
assert hashlib.sha256(a).hexdigest()=='209dd90bd6b48a8f7e8bf1ed67f963afd84adcfe9af9c2ff9dbd2293b90c0862'
b=a.replace(b'kMaxFps = 60;',b'kMaxFps = 120;')
assert a!=b
(NEW/'refresh.patch').write_bytes(b''.join(difflib.diff_bytes(difflib.unified_diff,a.splitlines(True),b.splitlines(True),b'a/kernel/hostlink.h',b'b/kernel/hostlink.h')))
rep('launch_wsl.py','"native.patch")','"native.patch","refresh.patch")')
rep('launch_wsl.py',"'15','24','30','45','60'","'15','24','30','45','60','90','120'")
rep('launch_wsl.py',"'4','6','8','10','12','16'","'1','2','3','4','5','6','7','8','10','12','16'")
rep('start_desktop.py','choices=[15,24,30,45,60]','choices=[15,24,30,45,60,90,120]')
rep('start_desktop.py','choices=[4,6,8,10,12,16]','choices=[1,2,3,4,5,6,7,8,10,12,16]')
rep('start_desktop.py','    args=ap.parse_args()',"""    ap.add_argument('--schedule',choices=['parallel','solo','wait','hybrid','wide'],default='hybrid',help='software rasterizer scheduling policy for the instrumented test adapter')
    ap.add_argument('--experiment',action='store_true',help='opt in to runtime performance crossovers on this isolated demo only')
    args=ap.parse_args()
    if args.experiment and not (args.demo and args.renderer in ('adaptive','hardware') and not args.benchmark):
        ap.error('--experiment requires --demo and a MetalD3D renderer')
    os.environ['WSM_SCHEDULE']=args.schedule
    os.environ['WSM_EXPERIMENT']='1' if args.experiment else '0'""")
rep('stage.py','    prefix=hashlib.sha256',"""    # Keep calibrated shader rules immutable. Only the scoped Mesa adapter
    # is replaced, using a separate checksum-verified local build.
    entry=repo.parent/'gpu-ops/g8/build/lvp-perf.so'
    if entry.resolve()!=entry or not entry.is_file():raise ValueError('Missing v26 adapter')
    code=entry.read_bytes()
    if hashlib.sha256(code).hexdigest()!=entry.with_suffix('.sha256').read_text().strip():
        raise ValueError('Invalid v26 adapter digest')
    if not code.startswith(b'\\x7fELF\\x02') or code[18:20]!=b'\\xb7\\x00':
        raise ValueError('Not an ARM64 library')
    (out/'lvp-md.so').write_bytes(code)
    if mode=='adaptive':
        w=out/'worker/tools/live_worker.py'
        content=w.read_bytes()
        if content.count(b'wsm-g3-v25-')!=1:raise ValueError('Unexpected worker session validation')
        w.write_bytes(content.replace(b'wsm-g3-v25-',b'wsm-g3-v26-'))
    tune={'parallel':0,'solo':5,'wait':2,'hybrid':7,'wide':15}[os.environ.get('WSM_SCHEDULE','hybrid')]
    if os.environ.get('WSM_EXPERIMENT')=='1':
        tune|=16
        (dm/'tune-opt-in').write_text('WSM26 experiment\\n')
    (dm/'tune').write_text(str(tune)+'\\n')
    print(f'Mesa v26 scheduling={tune} | adapter={hashlib.sha256(code).hexdigest()[:16]}',flush=True)
    prefix=hashlib.sha256""")
print(NEW)
