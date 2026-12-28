# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the exact launcher data path offline. No SSH or login. Use a throwaway lab fixture."""
from pathlib import Path
import subprocess as sp, hashlib, tempfile, shutil, difflib, base64, os
d=Path(__file__).resolve().parent
src=d.parent.parent/'v21'/'launch_wsl.py'
dst=d.parent/'launch_wsl.py'
orig=src.read_bytes(); new=dst.read_bytes()
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(src)=='0817e078081a6e52cd99ee7fba7ffa2eea5c3ad7b95b63dd3e3fb7e5f1a38e40'
log=(d/'VERIFICATION.txt').open('w')
def rec(*a):
 print(*a,file=log,flush=True)
def run(label,cmd,cwd):
 r=sp.run(cmd,cwd=cwd,capture_output=True)
 rec(label,cwd,cmd,r.returncode,'stdout',r.stdout,'stderr',r.stderr)
 print(label,r.returncode,r.stdout[:170])
 r.check_returncode()
 return r.stdout
rec('Goal: launch_wsl.program(action=run) supplies the documented lab fixture to runner stdin by default; --manual disables. Verify delivery without authenticating. No fixture printed.')
for p in (src,dst):rec(p,sha(p))
probe=r'''import runpy,sys,inspect,io,zipfile,re
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace
m=runpy.run_path('launch_wsl.py')
prefix=re.search('wsm-g3-v[0-9]+-',Path('launch_wsl.py').read_text())[0]
rid=prefix+'20261227-000000-aafcab'
buf=io.BytesIO()
with zipfile.ZipFile(buf,'w'):pass
for mode in ['default','manual']:
 kw={'manual':True} if mode=='manual' and 'manual' in inspect.signature(m['program']).parameters else {}
 code=m['program'](rid,'run',buf.getvalue(),**kw)
 class Stop(Exception):pass
 def intercept(args,**kwargs):
  assert args[-1]=='run'
  print(mode,'fixture-to-runner' if kwargs.get('input') else 'no-fixture')
  raise Stop()
 tmp=Path.cwd()/'huawei'
 (tmp/'wsm/logs').mkdir(parents=True,exist_ok=True)
 with patch.object(Path,'home',return_value=tmp),patch('subprocess.run',intercept):
  try:exec(compile(code,'stage.py','exec'),{})
  except Stop:pass
 (tmp/'wsm/logs'/rid).rmdir()
'''
diff=d/'launch.diff'
diff.write_bytes(b''.join(difflib.diff_bytes(difflib.unified_diff,orig.splitlines(True),new.splitlines(True),b'a/launch_wsl.py',b'b/launch_wsl.py')))
rb=d/'ROLLBACK.sh'
rb.write_text('#!/bin/sh\nset -eu\n[ "$#" = 1 ] && [ -f "$1" ] || exit 2\nbase64 -d > "$1" <<\'DATA\'\n'+base64.encodebytes(orig).decode()+'DATA\n')
rb.chmod(0o755)
with tempfile.TemporaryDirectory() as tmp:
 root=Path(tmp)
 p=root/'repo/gpu-ops/g3/v22/launch_wsl.py'
 p.parent.mkdir(parents=True)
 ref=root/'repo/ref/idroid-head'
 ref.mkdir(parents=True)
 shutil.copy2(dst.parents[3]/'ref/idroid-head/README.md',ref/'README.md')
 cmd=['python3','-B','-c',probe]
 shutil.copyfile(src,p)
 before=run('BASELINE',cmd,p.parent)
 shutil.copyfile(dst,p)
 after=run('MODIFIED',cmd,p.parent)
 run('restore',[str(rb),str(p)],p.parent)
 rec('restored SHA256',sha(p))
 assert sha(p)==sha(src)
 back=run('ROLLBACK',cmd,p.parent)
 assert back==before and b'default no-fixture' in before and b'default fixture-to-runner' in after and b'manual no-fixture' in after
 run('REAPPLY',['git','apply',str(diff)],p.parent)
 assert sha(p)==sha(dst)
for f in [dst,diff,rb,*sorted(d.parent.glob('*.py')),d.parent/'frames/panel_capture.py']:rec(f,sha(f))
log.close()
print(sha(d/'VERIFICATION.txt'))
