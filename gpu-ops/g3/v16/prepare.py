# SPDX-License-Identifier: GPL-3.0-or-later
import io,zipfile,difflib
from pathlib import Path
import launch_wsl as L
z=zipfile.ZipFile(io.BytesIO(L.bundle()))
out=[]
def edit(name,*edits):
    a=b=z.read('src/'+name).decode()
    for prev,nxt in edits:
        assert b.count(prev)==1,prev
        b=b.replace(prev,nxt)
    out.extend(difflib.unified_diff(a.splitlines(True),b.splitlines(True),'a/'+name,'b/'+name))
edit('kernel/bsd_lock.h',('  int host_error','  long long start = -1, len = -1;\n  int host_error'))
edit('kernel/bsd_lock.cpp',('  if (meta) meta->type', '  if (meta) { meta->start = df.start; meta->len = df.len; }\n  if (meta) meta->type'))
edit('kernel/bsd.cpp', ('      return fs15::report(r, meta.called',r'''      if (meta.called) {
        static std::atomic<unsigned> sample_count{0};
        int fd = static_cast<int>(a[0]);
        if (sample_count.fetch_add(1) < 320) {
          char guest[path::kMax] = {};
          struct stat st{};
          if (fd_guest_path(fd, guest) && fstat(fd, &st) == 0) {
            std::string_view v(guest);
            int kind = v.ends_with("-shm") ? 1 : v.ends_with("-wal") ? 2 :
                       v.ends_with(".sqlite3") ? 3 : v.ends_with(".db") ? 4 :
                       v.ends_with(".sqlite") ? 5 : 0;
            int zone = v.starts_with("/System/Library/") ? 1 :
                       v.starts_with("/private/var/") ? 2 : v.starts_with("/Library/") ? 3 :
                       v.starts_with("/usr/") ? 4 : v.starts_with("/System/") ? 5 : 0;
            int db = v.find("TrustStore") != v.npos ? 1 : v.find("valid") != v.npos ? 2 :
                     v.find("ocsp") != v.npos ? 3 : v.find("pinning") != v.npos ? 4 :
                     v.find("trust") != v.npos ? 5 : v.find("cert") != v.npos ? 6 : 0;
            logf("lock16 tid=%d fd=%d kind=%d zone=%d db=%d sealed=%d file=%llu start=%lld len=%lld cmd=%d type=%d err=%d",
                 gettid(), fd, kind, zone, db, d::is_macos_sealed_guest_path(guest) ? 1 : 0,
                 static_cast<unsigned long long>(st.st_ino), meta.start, meta.len,
                 static_cast<int>(a[1]), meta.type, r.err);
          }
        }
      }
      return fs15::report(r, meta.called'''))
Path("lock16.patch").write_text(''.join(out))
