#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage only this project's artifacts into the read-only lab mount; apply at the next buffer boundary."""
from pathlib import Path
import sys, io, re, json, zipfile, base64, hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'g4'))
import link
base=Path(__file__).resolve().parents[3]/'MetalD3D'/'build'/'wsm'
def files(lib,shaders,opts):
    assert re.fullmatch(r'[0-9a-z-]+\.so',lib) and re.fullmatch(r'[a-z0-9-]+',shaders)
    b=(base/lib).read_bytes()
    assert b[:5]==b'\x7fELF\x02' and b[18:20]==b'\xb7\x00'
    yield 'libmetald3d.so',b
    dp=base/shaders
    assert dp.resolve().is_relative_to(base.resolve()) and dp.is_dir()
    for obj in sorted(dp.glob('*.dxil')):
        assert re.fullmatch(r'[0-9a-f]{64}',obj.stem)
        raw=obj.read_bytes()
        assert raw[:4]==b'DXBC' and len(raw)<2<<20
        yield 'shaders/'+obj.name,raw
        yield 'shaders/'+obj.stem+'.bind',obj.with_suffix('.bind').read_bytes()
    if opts:
        if not re.fullmatch('[A-Za-z0-9_., /:=\\n-]{1,32000}',opts):raise ValueError("config")
        yield 'mode.txt',opts.encode()
def make(lib,shaders,opts):
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for name,data in files(lib,shaders,opts):
            z.writestr(zipfile.ZipInfo(name),data,compress_type=zipfile.ZIP_DEFLATED)
    return out.getvalue()
operation="""
import io,zipfile
p=root.parent/'logs'/name
assert p.resolve()==p and p.is_dir()
st=json.loads((p/'status.json').read_bytes())
assert st['renderer']=='lab' and st['demo'] and st['phase']=='boot' and not st['stopped'] and st['run']==name and st['volume']=='wsm-macos-data-g3-v10'
info=json.loads(sp.check_output(['docker','inspect',st['container']]))[0]
assert info['Name']=='/'+name and info['State']['Running'] and info['Id']==st['container']
md=p/'md'
assert (md/'tune-opt-in').read_text()=='WSM26 experiment\\n'
assert hashlib.sha256((p/'lvp-md.so').read_bytes()).hexdigest()==json.loads((p/'inputs.json').read_bytes())['files']['lvp-md.so']
assert md.resolve()==md and any(m['Destination']=='/opt/wsm/md' and not m['RW'] and m['Source']==str(md) for m in info['Mounts'])
if payload:
    blob=base64.b64decode(payload,validate=True)
    assert hashlib.sha256(blob).hexdigest()==sha
    tmp=md/('r'+str(rev))
    tmp.mkdir(mode=0o700)
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for fn in z.namelist():
            assert (tmp/fn).resolve().is_relative_to(tmp)
            z.extract(fn,tmp)
    (tmp/'libmetald3d.so').chmod(0o500)
    print('verified revision',rev,'sha',sha)
if rev:assert (md/('r'+str(rev))/'libmetald3d.so').is_file()
nextpath=md/('set-'+os.urandom(5).hex())
nextpath.write_text(str(rev)+chr(10))
nextpath.replace(md/'revision')
print('active',int((md/'revision').read_text()))
"""
if __name__=='__main__':
    name,rev=sys.argv[1],int(sys.argv[2])
    assert re.fullmatch('wsm-g3-v26-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}',name) and 0<=rev<10000
    raw=make(sys.argv[3],sys.argv[4],sys.argv[5] if len(sys.argv)>5 else '') if len(sys.argv)>3 else b''
    sha=hashlib.sha256(raw).hexdigest()
    link.run('name=%r\nrev=%d\nsha=%r\npayload=%r\n'%(name,rev,sha,base64.b64encode(raw))+operation)
    if raw:
        root=Path(__file__).resolve().parents[3]/'wsm-logs'/name
        with (root/f'md-{rev}.json').open('x') as f:json.dump(dict(sha256=sha,size=len(raw),source=sys.argv[3:]),f)
