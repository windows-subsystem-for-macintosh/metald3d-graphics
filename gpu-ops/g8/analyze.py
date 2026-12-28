#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
import sys,json,collections
from pathlib import Path
def analyze(file,minimum=10):
    data=json.loads(file.read_bytes())
    active=[r for r in data['samples'] if r['b']['frames']-r['a']['frames']>=minimum]
    assert active
    frames=sum(r['b']['frames']-r['a']['frames'] for r in active)
    elapsed=sum(r['dt'] for r in active)
    print(data['tag'],'frames',frames,'seconds',round(elapsed,3),'fps',round(frames/elapsed,2),'ms/frame',round(1000*elapsed/frames,2))
    procs,ts=collections.Counter(),collections.Counter()
    queue=collections.Counter();totals=collections.Counter()
    for r in active:
        for t in r['threads']:
            tag=t['proc']+' / '+t['name']
            procs[t['proc']]+=t['cpu']
            ts[tag]+=t['cpu']
            queue[tag]+=t['ready']
        for k in ('metal','scanout'):
            if r['b'].get(k) and r['a'].get(k):
                counts=('opportunities','taken','software','memo','checks','dynamic','submits','ticks') if k=='metal' else ('submits','calls','gpu_ms','full_encodes','dispatch_ms','recv_ms','encode_ms','bytes')
                for field in counts:totals[k+'.'+field]+=r['b'][k][field]-r['a'][k][field]
    print('CPU core-ms/panel frame',[(k,round(t/frames,2)) for k,t in procs.most_common(8)])
    print('CPU and ready queue per frame',[(k,round(t/frames,2),round(queue[k]/frames,2)) for k,t in ts.most_common(12)])
    if 'metal.ticks' in totals:
        totals['metal.ms']=1000*totals.pop('metal.ticks')/active[-1]['b']['metal']['frequency']
    print('per frame',{k:round(v/frames,3) for k,v in totals.items()})
    return dict(measured=len(active),frames=frames,seconds=elapsed,processes=procs,threads=ts,queue=queue,totals=totals)
if __name__=='__main__':
    for name in sys.argv[1:]:analyze(Path(name))
