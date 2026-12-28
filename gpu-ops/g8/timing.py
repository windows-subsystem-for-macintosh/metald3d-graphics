#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read only the render, compositor, panel and workload CPU counters in the current WSM test guest."""
import json,re,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'g4'))
import link

PROBE=r'''
from pathlib import Path
import time,os,json,urllib.request
import collections
names=['gpu-host','WindowServer','Safari','Finder','com.apple.WebKi','python3','launchd','Calculator']
root=Path('/proc')
rate=os.sysconf('SC_CLK_TCK')
def threads():
    snap={}
    for folder in root.glob('[0-9]*'):
        if folder.name==str(os.getpid()):continue
        try:
            process=(folder/'comm').read_text().strip()
            if process not in names:continue
            for t in (folder/'task').iterdir():
                try:
                    s=(t/'stat').read_text()
                    row=s.rsplit(')',1)[1].split()
                    td=s.split('(',1)[1].rsplit(')',1)[0]
                    runtime,ready,n=map(int,(t/'schedstat').read_text().split()[:3])
                    snap[t.name]=(process,td,runtime,ready,n,int(row[11]),int(row[12]))
                except (ValueError,OSError,IndexError):pass
        except OSError:pass
    return snap
op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
def status():
    with op.open('http://127.0.0.1:8080/api/status',timeout=4.0) as res:
        return json.load(res)
def sample():
    ts=time.monotonic()
    s=status()
    assert s['aqua']=='desktop' and s['connected']
    return time.time(),ts,s,threads()
start=sample()
assert len(start[-1])>4
records=[]
for k in range(seconds):
    time.sleep(max(0.,start[1]+1-time.monotonic()))
    end=sample()
    delta=end[1]-start[1]
    vals=[]
    for tid,v in end[-1].items():
        a=start[-1].get(tid)
        if not a or a[0]!=v[0]:continue
        r=[v[j]-a[j] for j in range(2,7)]
        if not r[0] and not r[2] and not r[3] and not r[4]:continue
        vals.append(dict(proc=v[0],name=v[1],tid=tid,cpu=r[0]/1e6,ready=r[1]/1e6,switches=r[2],user=r[3]/rate*1000,sys=r[4]/rate*1000))
    records.append(dict(from_utc=start[0],to_utc=end[0],dt=delta,a=start[2],b=end[2],threads=vals))
    start=end
print(json.dumps(dict(samples=records,cores=len(os.sched_getaffinity(0)))))
'''
REMOTE=r'''
import time
base=root.parent/'logs'/name
assert base.resolve()==base
s=json.loads((base/'status.json').read_bytes())
assert s['run']==name and s['volume']=='wsm-macos-data-g3-v10' and s['phase']=='boot' and not s['stopped']
c=s['container'];i=json.loads(sp.check_output(['docker','inspect',c]))[0]
assert i['State']['Running'] and i['Name']=='/'+name and i['Id']==c and i['Image']==s['image']
r=sp.run(['docker','exec','-i',c,'python3','-B','-I','-'],input=probe.encode(),stdout=sp.PIPE,check=True,timeout=seconds+32)
print(r.stdout.decode())
'''

if __name__=='__main__':
    name,tag,n=sys.argv[1:];n=int(n)
    assert re.fullmatch(r'wsm-g3-v2[56]-\d{8}-\d{6}-[0-9a-f]{6}',name)
    assert re.fullmatch('[a-z0-9-]+',tag) and 2<=n<=80
    folder=HERE.parents[1]/'wsm-logs'/name
    dest=folder/('cost-'+tag+'.json')
    assert folder.resolve()==folder and not dest.exists()
    print('starting',name,tag,n,flush=True)
    result=json.loads(link.run('name=%r\nseconds=%d\nprobe=%r\n'%(name,n,'seconds='+str(n)+'\n'+PROBE)+REMOTE,cap=True))
    result.update(run=name,tag=tag)
    with dest.open('x') as f:json.dump(result,f)
    print(tag,[r['b']['frames']-r['a']['frames'] for r in result['samples']])
