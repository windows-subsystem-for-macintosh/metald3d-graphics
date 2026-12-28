#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the standalone Windows client archive; no credentials, guest data or shaders."""
import hashlib,struct,json
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED,ZipInfo

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
ZIP=ROOT/'wsm-logs/WSM-D3D12-Window.zip'
def digest(raw):return hashlib.sha256(raw).hexdigest()
def cmd(name,op,wait=False):
    source=['@echo off','setlocal','pushd "%~dp0" || exit /b 1',
        'echo WSM Direct - F11 full-screen, Alt+drag move, Alt+F4 exit.',
        name+'\\WSMWindow.exe '+op+' %*','set "rc=%errorlevel%"']
    if wait:source+=['pause']
    else:source+=['if not "%rc%"=="0" pause']
    return ('\r\n'.join(source+['popd','exit /b %rc%',''])).encode('ascii')

def package():
    entries={}
    for arch,kind in [('x64',0x8664),('arm64',0xaa64)]:
        buf=(HERE/'build'/arch/'WSMWindow.exe').read_bytes()
        offset=struct.unpack_from('<I',buf,60)[0]
        assert buf[:2]==b'MZ' and buf[offset:offset+4]==b'PE\0\0' and struct.unpack_from('<H',buf,offset+4)[0]==kind
        entries[arch+'/WSMWindow.exe']=buf
    entries['Open-MateBook.cmd']=cmd('arm64','--matebook')
    entries['Open-MateBook-Fullscreen.cmd']=cmd('arm64','--matebook --fullscreen')
    entries['Open-Developer.cmd']=cmd('x64','--jpeg')
    entries['Check-MateBook.cmd']=cmd('arm64','--matebook --self-test',True)
    entries['Check-Developer.cmd']=cmd('x64','--self-test',True)
    entries['README.md']=(HERE/'README.md').read_bytes()
    entries['LICENSE.txt']=(ROOT/'MetalD3D/LICENSE').read_bytes()
    for f in ('window/main.cpp','window/presenter.hpp','window/channel.hpp','build.ps1'):
        entries['source/'+f]=(HERE/f).read_bytes()
    entries['SHA256SUMS.txt']=''.join(digest(data)+'  '+name+'\n' for name,data in sorted(entries.items())).encode('ascii')
    with ZipFile(ZIP,'w') as z:
        for name,data in sorted(entries.items()):
            info=ZipInfo(name,(2026,12,27,0,0,0));info.compress_type=ZIP_DEFLATED
            z.writestr(info,data)
    with ZipFile(ZIP) as z:
        assert not z.testzip() and sorted(z.namelist())==sorted(entries)
        for name,data in entries.items():assert data==z.read(name)
        for line in z.read('SHA256SUMS.txt').decode().splitlines():
            sha,name=line.split('  ',1)
            assert digest(z.read(name))==sha
    print('client bundle',ZIP,ZIP.stat().st_size,len(entries),digest(ZIP.read_bytes()))

if __name__=='__main__':package()
