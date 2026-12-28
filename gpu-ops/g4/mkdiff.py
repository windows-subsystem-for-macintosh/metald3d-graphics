# SPDX-License-Identifier: GPL-3.0-or-later
"""Local kernel adapter; emit only the patch, keep the checked-out source pristine."""
from pathlib import Path
import difflib
src='kernel/hostlink.cpp'
a=b=(Path('../../ref/idroid-head')/src).read_text()
def edit(x,y):
    global b
    assert b.count(x)==1,x
    b=b.replace(x,y)
edit('  bool wants_cursor = false;', '  bool raw = false;  // IDRW opt-in; the client owns downstream colour conversion\n  bool wants_cursor = false;')
edit('    } else if (magic == kCursorOptInMagic) {','''    } else if (magic == 0x57524449u) {  // IDRW v1 (20 bytes)
      pthread_mutex_lock(&g_lock);
      client->raw = (w[0] == 1);
      pthread_mutex_unlock(&g_lock);
      continue;
    } else if (magic == kCursorOptInMagic) {''')
edit('// Reads the picture into ' + chr(96)+'out'+chr(96)+' as RGBA. Returns a hash of it, or 0 if there is none.', '''// Return an independent, row-tight snapshot. Preserve front_lock's cpu_reads
// synchronization and release its hold before doing socket or D3D12 work.
bool scan_native(std::vector<uint8_t>* out, uint32_t* hdr) {
  auto lock = g_scanout_lock.load();
  auto unlock = g_scanout_unlock.load();
  Picture p{};
  if (!lock || !unlock || !lock(&p)) return false;
  const size_t row = size_t(p.width) * (p.rgba16f ? 8u : 4u);
  if (!p.pixels || p.width != 1280 || p.height != 800 || p.bytes_per_row < row) {
    unlock();
    return false;
  }
  out->resize(row * p.height);
  if (p.bytes_per_row == row) {
    memcpy(out->data(), p.pixels, row * p.height);
  } else {
    for (unsigned y = 0; y < p.height; y++)
      memcpy(out->data() + y * row, p.pixels + y * p.bytes_per_row, row);
  }
  unlock();
  hdr[0] = p.rgba16f ? 0x48464449u : 0x424e4449u; // IDFH (RGhA), IDNB (BGRA)
  hdr[1] = p.width;
  hdr[2] = p.height;
  return true;
}

// Legacy IDFB output: leave non-opted-in clients unchanged.''')
edit('    bool cursor_pos_changed = false;', '    bool raw = false;\n    bool cursor_pos_changed = false;')
edit('    pthread_mutex_unlock(&g_lock);\n    if (gone) break;','    raw = client.raw;\n    pthread_mutex_unlock(&g_lock);\n    if (gone) break;')
edit('    uint64_t hash = scan(&out, &w, &h);','''    if (raw && scan_native(&out, hdr)) {
      hdr[3] = seen;
      if (!write_all(fd, hdr, sizeof hdr) || !write_all(fd, out.data(), out.size())) break;
      continue;
    }
    uint64_t hash = scan(&out, &w, &h);''')
Path('../g3/v23/native.patch').write_text(''.join(difflib.unified_diff(a.splitlines(True),b.splitlines(True),'a/'+src,'b/'+src)))
