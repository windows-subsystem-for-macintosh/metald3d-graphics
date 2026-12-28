#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test our own compiled native Windows ARM64 binary on the isolated WSM development host.
No system changes. Only the hidden check/test modes can be requested from this bridge.
"""
import hashlib,re,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'g4'))
import link

if __name__=='__main__':
    program=HERE/'build/arm64/WSMWindow.exe'
    data=program.read_bytes()
    pe=int.from_bytes(data[60:64],'little')
    assert data[:2]==b'MZ' and data[pe:pe+6]==b'PE\0\0\x64\xaa'
    digest=hashlib.sha256(data).hexdigest()
    key='window/'+digest[:16]+'/WSMWindow.exe'
    label=sys.argv[1]
    assert re.fullmatch('[a-z0-9-]{1,55}',label)
    args=sys.argv[2:]
    assert args[0] in ('--check','--self-test')
    assert set(v for v in args if not v.isdigit())<={'--raw','--jpeg','--check','--offscreen','--frames','--seconds','--self-test'}
    if '--self-test' in args:link.put(program,key)
    invoke="""p=safe(%r)
assert p.is_file() and p.resolve().is_relative_to(root) and hashlib.sha256(p.read_bytes()).hexdigest()==%r
env=os.environ.copy()
if not p.stat().st_mode & 0o100:p.chmod(0o700)
r=sp.run([str(p.resolve()),'--matebook',*%r],capture_output=True,timeout=130,stdin=sp.DEVNULL,env=env)
print(json.dumps(dict(stdout=r.stdout.decode('utf8','replace'),stderr=r.stderr.decode('utf8','replace'),exit=r.returncode)))
"""%(key,digest,args)
    result=json.loads(link.run(invoke,True))
    result.update(sha256=digest,arch='ARM64',args=['--matebook',*args])
    print(result)
    (HERE/'receipts'/(label+'.json')).write_text(json.dumps(result,indent=2)+'\n')
    sys.exit(result['exit'])
