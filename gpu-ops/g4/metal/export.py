# SPDX-License-Identifier: GPL-3.0-or-later
"""Extract only the project's G2 test library section from its own metaltri test."""
from pathlib import Path
import struct,hashlib
src=Path.home()/'wsm/g2-bin/metaltri'
b=src.read_bytes()
assert struct.unpack_from('<I',b)[0]==0xfeedfacf
off=32
lib=None
for i in range(struct.unpack_from('<I',b,16)[0]):
    typ,n=struct.unpack_from('<II',b,off)
    if typ==25:
        for k in range(struct.unpack_from('<I',b,off+64)[0]):
            index=off+72+80*k
            sec,segment,addr,size,pos=struct.unpack_from('<16s16sQQI',b,index)
            if sec.rstrip(b'\0')==b'__metallib' and segment.rstrip(b'\0')==b'__DATA':
                lib=b[pos:pos+size]
    off+=n
assert lib and lib[:4]==b'MTLB' and b'triple_plus_one' in lib and b'tri_vertex_own' in lib
Path('metaltri.metallib').write_bytes(lib)
print('G2 test',hashlib.sha256(b).hexdigest(),'metallib',len(lib),hashlib.sha256(lib).hexdigest())
