from pathlib import Path
import hashlib as h,subprocess as s,shutil,difflib,base64
a=Path('launch.py')
b=Path('launch_wsl.py')
d=Path('txn-lf')
raw=a.read_bytes()
digest=lambda p:h.sha256(p.read_bytes()).hexdigest()
log=(d/'VERIFICATION.txt').open('w')
def note(*x):
 print(*x,file=log,flush=True)
 print(*x,flush=True)
def run(label,*args):
 r=s.run(args,capture_output=True)
 note(label,args,r.returncode,'stdout',r.stdout,'stderr',r.stderr)
 return r
note(a.resolve(),digest(a),'bundle: normalize IPC patch for LF source')
x=run('BASELINE','python3',str(a),'check')
old="""            subprocess.run(['git', 'apply', '--whitespace=error-all', str(patch)], cwd=src, check=True)"""
new=r"""            data = patch.read_bytes()
            if rel == 'ipc/v15-ipc.patch' and b'\r\n' not in (src/'kernel/ipc.cpp').read_bytes():
                data = data.replace(b'\r\n', b'\n')
            subprocess.run(['git', 'apply', '--whitespace=error-all', '-'], input=data, cwd=src, check=True)"""
out=raw.replace(old.encode(),new.encode())
assert out!=raw
b.write_bytes(out)
p=d/'launch.diff'
p.write_bytes(b''.join(difflib.diff_bytes(difflib.unified_diff,raw.splitlines(True),out.splitlines(True),b'a/launch.py',b'b/launch.py')))
rb=d/'ROLLBACK.sh'
rb.write_text('#!/bin/sh\nset -eu\n[ "$#" = 1 ] && [ -f "$1" ] || exit 2\nbase64 -d > "$1" <<\'DATA\'\n'+base64.encodebytes(raw).decode()+'DATA\n')
rb.chmod(0o755)
y=run('MODIFIED','python3',str(b),'check')
c=Path('txn-lf/../launch_restore.py')
shutil.copyfile(b,c)
assert not run('restore',str(rb),str(c)).returncode
note('restored',digest(c))
z=run('ROLLBACK','python3',str(c),'check')
assert digest(c)==digest(a)
c.unlink()
shutil.copyfile(a,d/a)
s.run(['git','apply',p.name],cwd=d,check=True)
assert (d/a).read_bytes()==out
b.write_bytes(out)
for f in [b,p,rb]:note(f.resolve(),digest(f))
log.close()
print((d/'VERIFICATION.txt').resolve(),digest(d/'VERIFICATION.txt'))
assert x.returncode==z.returncode==1 and not y.returncode
