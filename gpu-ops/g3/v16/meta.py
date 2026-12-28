# SPDX-License-Identifier: GPL-3.0-or-later
import os,stat
for p in (root/'private/var').rglob('ocsp*.sqlite3*'):
 s=p.lstat()
 if not stat.S_ISREG(s.st_mode):continue
 print(s.st_ino,p.name,oct(s.st_mode),s.st_size,s.st_uid,s.st_gid,os.listxattr(p))
 if s.st_ino==1802424:
  for d in [p,p.parent,p.parent.parent]:
   print(str(d) if 'Keychains' in str(d) or 'trustd' in str(d) else d.name,[(k,os.getxattr(d,k)[:12].hex()) for k in os.listxattr(d) if k.startswith('user.') and any(z in k for z in ('uid','gid','mode','owner'))])
