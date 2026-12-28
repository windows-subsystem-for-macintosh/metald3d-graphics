#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rank the CPU software raster command groups in an isolated trace window."""
from pathlib import Path
import sys,re,json,hashlib,collections
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE.parent/'g4'))
import link
HOST=r"""
d=root.parent/'logs'/name
assert d.resolve()==d
s=json.loads((d/'status.json').read_bytes())
assert s['run']==name and s['renderer']=='lab' and s['demo'] and s['volume']=='wsm-macos-data-g3-v10'
assert (d/'md/tune-opt-in').read_text()=='WSM26 experiment\n'
with (d/'render.log').open('rb') as f:
    f.seek(start)
    data=f.read(end-start)
assert len(data)==end-start
print(hashlib.sha256(data).hexdigest(),base64.b64encode(data).decode())
"""
def analyze(folder,label,online=False):
    rows=[json.loads(x) for x in (folder/'profile-windows.jsonl').read_bytes().splitlines()]
    on,off=[x for x in rows if x['label']==label]
    assert on['mode']=='on' and off['mode']=='off' and off['before']==55 and on['revision']==off['revision']
    start=on['post']['end'];end=off['pre']['end']
    assert 0<=start<end and end-start<1500000
    if online:
        import base64
        raw=link.run('name=%r\nstart=%d\nend=%d\n'%(folder.name,start,end)+HOST,True)
        digest,enc=raw.split()
        span=base64.b64decode(enc,validate=True)
        assert hashlib.sha256(span).hexdigest()==digest.decode()
    else:
        span=(folder/'render.log').read_bytes()[start:end]
    used=collections.Counter(); count=collections.Counter();workers=set()
    for m in re.finditer(rb'md3d bins worker=(\d+) tag=([0-9a-f]{12}) ns=(\d+) samples=(\d+)',span):
        worker,tag,cost,n=m.groups();tag=tag.decode();workers.add(int(worker))
        used[tag]+=int(cost);count[tag]+=int(n)
    total=sum(used.values())
    assert total and len(workers)>1
    result=dict(label=label,run=folder.name,seconds=round(off['pre']['time']-on['post']['time'],3),
                range=[start,end],sha256=hashlib.sha256(span).hexdigest(),workers=sorted(workers),
                revision=on['revision'],worker_ms=round(total/1e6,3),
                groups=[dict(tag=k,ms=round(v/1e6,3),share=round(v*100/total,3),commands=count[k]) for k,v in used.most_common()])
    return result
if __name__=='__main__':
    name,label=sys.argv[1:3];assert re.fullmatch('wsm-g3-v26-\\d{8}-\\d{6}-[0-9a-f]{6}',name)
    assert re.fullmatch('[a-z0-9-]+',label)
    folder=ROOT/'wsm-logs'/name
    r=analyze(folder,label,'--live' in sys.argv[3:])
    p=folder/('profile-'+label+'.json')
    if p.exists():assert json.loads(p.read_bytes())==r
    else:p.write_text(json.dumps(r,indent=2)+'\n')
    print(label,r['worker_ms'],r['workers'],[(g['tag'],g['share'],g['commands']) for g in r['groups'][:16]])
