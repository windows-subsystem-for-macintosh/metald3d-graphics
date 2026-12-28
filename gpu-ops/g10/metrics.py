#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure new WSM sequences, observations of DXGI display statistics, and content separately."""
import csv,math,json,hashlib,sys,re
from pathlib import Path
from statistics import median
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
LOG=ROOT/'wsm-logs'
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def rows(d,f):
    with (d/(f+'.csv')).open() as stream:
        return [{k:v if k in ('label','name') else float(v) for k,v in r.items()} for r in csv.DictReader(stream)]
def value(n):return round(n,3)
def pct(xs,p):return value(sorted(xs)[math.ceil(len(xs)*p)-1])
def measure(d):
    trials=rows(d,'trials');frames=rows(d,'frames');stats=rows(d,'statistics')
    result={}
    confirmed_ids={e["id"] for e in stats}
    for name in ('finder','safari'):
        items=[];gaps=[];latency=[];dwmgaps=[]
        for q in trials:
            if q['name']!=name:continue
            z=[r for r in frames if r['stage']==q['stage']]
            t0=q['begin'];t1=q['end']
            display=[r for r in stats if t0<=r['ms']<t1]
            assert 5980<=t1-t0<=6200 and len(z)>20 and len(display)>20
            assert all(t0<=r['ms']<=t1 and r['occluded']==0 for r in z)
            assert all(x['id']<y['id'] and x['seq']<y['seq'] for x,y in zip(z,z[1:]))
            assert all(x['id']<y['id'] for x,y in zip(display,display[1:]))
            assert not q['lost1'] and q['ack1']>q['ack0']
            if name=='finder':
                assert min(x['x'] for x in z)<100 and max(x['x'] for x in z)>245 and min(x['x'] for x in z)>=0
                moves=[y for x,y in zip(z,z[1:]) if abs(y['x']-x['x'])>1]
            else:
                moves=[r for r in z if r['diff']>1 and r['colors']>40]
            assert len(moves)>10
            ds=[b['ms']-a['ms'] for a,b in zip(z,z[1:])]
            gaps+=ds;latency.extend(x['present_ms'] for x in z)
            dwmgaps.extend(b['ms']-a['ms'] for a,b in zip(display,display[1:]))
            counts=len({x['id'] for x in display})
            seen=sum(r['id'] in confirmed_ids for r in z)
            items.append(dict(stage=int(q['stage']),ms=value(t1-t0),fresh=len(z),elapsed_start_s=value(t0/1000),
                 dxgi=counts,confirmed=seen,distinct=sum(r['id'] in confirmed_ids for r in moves),source_steps=int(z[-1]['seq']-z[0]['seq']+1),
                 fps=value(1000*len(z)/(t1-t0)),dxgi_fps=value(1000*counts/(t1-t0)),
                 content_fps=value(1000*len(moves)/(t1-t0)),p95_ms=pct(ds,.95),
                 sent=int(q['sent']),acks_inc_settle=int(q['ack1']-q['ack0'])))
        if not items:continue
        total=sum(x['ms'] for x in items)/1000
        rate=lambda field:value(sum(x[field] for x in items)/total)
        result[name]=dict(trials=items,duration=value(total),frames=sum(x['fresh'] for x in items),fps=rate('fresh'),
                   dxgi_fps=rate('dxgi'),content_fps=rate('distinct'),best_round=max(value(x['confirmed']*1000/x['ms']) for x in items),
                   confirmed_fps=rate('confirmed'),confirmed_frames=sum(x['confirmed'] for x in items),
                   p50_ms=pct(gaps,.5),p95_ms=pct(gaps,.95),dxgi_poll_p95_ms=pct(dwmgaps,.95),
                   put_p50_ms=pct(latency,.5),put_p95_ms=pct(latency,.95),gap_max=value(max(gaps)))
    return result

if __name__=='__main__':
    d=HERE/'receipts'/sys.argv[1]
    for key,v in measure(d).items():
        print(key,{k:z for k,z in v.items() if k!='trials'})
