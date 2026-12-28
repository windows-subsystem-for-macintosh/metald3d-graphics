# SPDX-License-Identifier: GPL-3.0-or-later
# Mounted on a newly created per-run directory. Never write to either input volume.
import os,stat,shutil
from pathlib import Path
rel='root/private/var/protected/trustd/private/FFFFEEEE-DDDD-CCCC-BBBB-AAAA0000011A'
src=Path('/data')/rel
ref=Path('/ref')/rel
out=Path.cwd()/'ocsp-shadow'
key='user.idroid.owner'
expected=bytes.fromhex('1a0100001a010000')
assert src.resolve()==src and ref.resolve()==ref and not list(out.iterdir())
assert (Path('/data/.wsm-v10-copy')).read_text()=='wsm-macos-data-g3'
names={'ocspcache.sqlite3'+s for s in ('','-wal','-shm')}
names.update({"com.apple.security.exception_reset_counter.plist","TrustSettings.plist"})
assert names=={p.name for p in src.iterdir()}
for n in ['',*sorted(names)]:
 expected=bytes.fromhex("1a01000014000000" if n=="TrustSettings.plist" else "1a0100001a010000")
 a,b,c=src/n,ref/n,out/n
 assert a.lstat().st_mode==b.lstat().st_mode==(0o100600 if n else 0o40700)
 assert os.getxattr(b,key)==expected and key not in os.listxattr(a)
 if n:
  assert a.stat().st_size<16<<20
  shutil.copy2(a,c)
  assert a.read_bytes()==c.read_bytes()
 else:
  shutil.copystat(a,c)
 os.setxattr(c,key,expected,os.XATTR_CREATE)
 assert os.getxattr(c,key)==expected and c.stat().st_mode==a.stat().st_mode
print('shadow ready: 6 owners restored, 5 files byte-identical')
