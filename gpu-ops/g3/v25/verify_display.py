#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reopen local records and calculate display continuity from the observed desktop forward."""
from pathlib import Path
import argparse, hashlib, json, statistics, collections, re
def check(folder,startseq=None):
    def obj(file):return json.loads(file.read_bytes())
    def rows(file):return [json.loads(x) for x in file.read_bytes().splitlines()]
    panel=folder/'panel'
    st=obj(folder/'status.json')
    assert st['after_verified'] and st['stopped'] and st['phase']=='captured'
    summary=obj(panel/'summary.json')
    procs=rows(panel/'process.jsonl')
    ev=rows(panel/'events.jsonl')
    checks=folder/'checks'
    shots=rows(checks/'shots.jsonl') if (checks/'shots.jsonl').is_file() else []
    def verify(p,h):
        raw=p.read_bytes()
        assert raw.startswith(b'\xff\xd8') and raw.endswith(b'\xff\xd9') and hashlib.sha256(raw).hexdigest()==h,p
    for x in shots:
        assert re.fullmatch('[a-z0-9-]{1,50}',x['label'])
        verify(checks/(x['label']+'.jpg'),x['sha256'])
    gate=obj(panel/'gate.json') if (panel/'gate.json').is_file() else None
    if gate and gate['phase']=='desktop':
        verify(panel/'desktop.jpg',gate['desktop_sha256'])
        if startseq is None:startseq=gate['history'][-1]['seq']
    if not startseq:raise ValueError('Pass --start-seq after visual inspection')
    first=next(i for i,x in enumerate(ev) if x.get('frame')==startseq)
    sample=ev[first:]
    fresh=[x for x in sample if 'frame' in x]
    low=sample[0]['elapsed_ms'];high=sample[-1]['elapsed_ms']
    for f,k in [('first','first'),('a','a'),('b','b'),('latest','latest')]:
        if not (panel/(f+'.jpg')).is_file():continue
        row=(summary['first'] if k=='first' else fresh[-1] if k=='latest' else summary['pair'][k])
        verify(panel/(f+'.jpg'),row['sha256'])
    if gate and gate['phase']=='desktop':
        assert any(x['sha256']==gate['desktop_sha256'] and x['frame']==gate['history'][-1]['seq'] for x in fresh)
    assert all(x['header_frame']==x['frame'] and x['jpeg_size']==[1280,800] for x in fresh)
    errors=[x for x in sample if (not x.get('panel',{}).get('connected') or not x['panel']['power']
         or (x['panel']['width'],x['panel']['height'])!=(1280,800)
         or x['result'] not in ('candidate','candidate_pair','duplicate_or_noise','cursor_sized','no_new_frame'))]
    process_rows=[x for x in procs if low<=x['elapsed_ms']<=high]
    pids={key:sorted({tuple(x['procs'].get(key,[])) for x in process_rows}) for key in
          ['Finder','Dock','WindowServer','SystemUIServer','gpu-host']}
    def gaps(items):return [b['elapsed_ms']-a['elapsed_ms'] for a,b in zip(items,items[1:])]
    ids=[x.get('panel',{}).get('frames',0) for x in sample]
    per_min=[]
    for start in range(low,high,60000):
        part=[x for x in sample if start<=x['elapsed_ms']<start+60000]
        per_min.append(dict(minute=len(per_min)+1,polls=len(part),fresh=sum('frame' in x for x in part),
               last=part[-1].get('panel',{}).get('frames') if part else None))
    out={'run':st['run'],'phase':st['phase'],'exit':st['exit'],'stopped':st['stopped'],'after_verified':st['after_verified'],
         'gate':gate,'start_seq':startseq,'end_seq':ids[-1],'start_ms':low,'end_ms':high,'seconds':round((high-low)/1000,3),
         'polls':len(sample),'records':dict(collections.Counter(x['result'] for x in sample)),
         'bad_polls':len(errors),'fresh_samples':len(fresh),'distinct_decoded_hashes':len(set(x['sha256'] for x in fresh)),
         'max_poll_gap_ms':max(gaps(sample),default=None),'max_observed_new_frame_gap_ms':max(gaps(fresh),default=None),
         'counter_regressions':sum(b<a for a,b in zip(ids,ids[1:])), 'process_samples':len(process_rows),
         'process_ids':pids, 'spot_checks':len(shots),'samples_per_minute':per_min,
         'interpretation':'Polls are not FPS. Same frame repeats are expected on an idle screen. Sampled data does not guarantee every rendered frame.'}
    out['continuous_10min']=(out['seconds']>=600 and len(fresh)>=3 and not errors and not out['counter_regressions']
        and out['max_poll_gap_ms']<=3000 and len(process_rows)>=100 and all(len(v)==1 and len(v[0])==1 for v in pids.values()))
    return out
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('folder',type=Path)
    ap.add_argument('--start-seq',type=int)
    a=ap.parse_args()
    print(json.dumps(check(a.folder,a.start_seq),indent=2))
