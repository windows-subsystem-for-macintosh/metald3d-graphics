# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import subprocess as sp, tempfile, hashlib,base64,difflib
d=Path(__file__).resolve().parent
old=d/'old-viewer.py'
new=d.parent/'viewer.py'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(old)=='a5299ba9a0bf1550da8d47c617be0776e5b6c8b1ba662368922b1c495959deed'
patch=d/'viewer.diff'
patch.write_bytes(b''.join(difflib.diff_bytes(difflib.unified_diff,old.read_bytes().splitlines(True),new.read_bytes().splitlines(True),b'a/viewer.py',b'b/viewer.py')))
rb=d/'ROLLBACK.sh'
rb.write_text('#!/bin/sh\nset -eu\n[ "$#" = 1 ] && [ -f "$1" ] || exit 2\nbase64 -d > "$1" <<\'DATA\'\n'+base64.encodebytes(old.read_bytes()).decode()+'DATA\n')
rb.chmod(0o755)
f=(d/'VERIFICATION.txt').open('w')
for p in (old,new,patch,rb):print(p.resolve(),sha(p),file=f)
print('viewer.augment inside runner.panel_with_seq. Identical simulated on-screen JPEG counter 42. Request with header X-WSM-After: 42. This fixture stubs PIL (GET reads already-encoded bytes).',file=f)
code=r"""from pathlib import Path
import sys,types,http.client,threading,runpy
sys.path.insert(1,sys.argv[1])
sys.modules['PIL']=types.SimpleNamespace(Image=None)
sys.modules['baseline']=types.SimpleNamespace(require=lambda ok,msg:None if ok else sys.exit(2))
import viewer
assert Path(viewer.__file__).resolve()==Path('viewer.py').resolve()
runner=runpy.run_path(str(Path(sys.argv[1])/'runner.py'))
src=runner['panel_with_seq'](Path(sys.argv[2]).read_bytes())
p={'__name__':'panel'}
exec(compile(src,'test.py','exec'),p)
db=p['PanelBridge']('127.0.0.1',1)
db.jpeg=b'fixture';db.frames=42;db.connected=True
server=p['ThreadingHTTPServer'](('127.0.0.1',0),p['make_handler'](db))
threading.Thread(target=server.serve_forever,daemon=True).start()
try:
 for last in ['0','42']:
  c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
  c.request('GET','/frame.jpg',headers={'X-WSM-After':last})
  r=c.getresponse();print(last,r.status,len(r.read()));c.close()
finally:
 server.shutdown();server.server_close()
"""
with tempfile.TemporaryDirectory() as root:
 root=Path(root)
 def run(label,cmd):
  r=sp.run(cmd,cwd=root,capture_output=True)
  print(label,cmd,r.returncode,'stdout',r.stdout,'stderr',r.stderr,file=f,flush=True)
  print(label,r.returncode,r.stdout)
  r.check_returncode()
  return r.stdout
 cmd=['python3','-B','-c',code,str(d.parent),str(d.parents[3]/'ref/idroid-head/docker/web-panel.py')]
 p=root/'viewer.py'
 p.write_bytes(old.read_bytes())
 a=run('BASELINE',cmd)
 run('APPLY',['git','apply',str(patch)])
 assert sha(p)==sha(new)
 b=run('MODIFIED',cmd)
 run('RESTORE',[str(rb),str(p)])
 assert sha(p)==sha(old)
 print('restored',sha(p),file=f)
 c=run('ROLLBACK',cmd)
 assert c==a and b'42 200 7' in a and b'42 204 0' in b
 run('REAPPLY',['git','apply',str(patch)])
 assert sha(p)==sha(new)
f.close()
print(sha(d/'VERIFICATION.txt'))
