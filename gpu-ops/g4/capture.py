#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Time-correlated cgroup CPU + sampled process + engine counters; restricted to the test container."""
import json,sys,re,subprocess as sp,base64
from pathlib import Path
import link
runid,label,seconds=sys.argv[1:4]
assert re.fullmatch(r'wsm-g3-v[0-9]{2}-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}',runid) and re.fullmatch('[a-z0-9-]+',label)
assert 0<int(seconds)<=180
script=r'''
import time,os,json,sys,urllib.request
from pathlib import Path
def grab():
    now=time.monotonic()
    r={'utc':time.time(),'mono':now,'cpu':{},'rss':{}}
    path=Path('/sys/fs/cgroup')
    if (path/'cpu.stat').exists():
        r['total_us']=int((path/'cpu.stat').read_text().split()[1])
        r['mem']=int((path/'memory.current').read_text())
    for p in Path('/proc').glob('[0-9]*'):
        try:
            name=(p/'comm').read_text().strip()
            if name not in {'gpu-host','python3','Finder','WindowServer','Dock','loginwindow','WindowManager'}:continue
            key=name+':'+p.name
            r['cpu'][key]=sum(map(int,(p/'stat').read_text().split()[13:15]))/os.sysconf('SC_CLK_TCK')
            r['rss'][key]=int((p/'statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')
        except OSError:pass
    try:
        r['panel']=json.load(urllib.request.build_opener(urllib.request.ProxyHandler({})).open('http://127.0.0.1:8080/api/status',timeout=1))
    except OSError:pass
    print(json.dumps(r),flush=True)
start=time.monotonic()
while time.monotonic()<start+int(sys.argv[1]):
    grab();time.sleep(.490)
grab()
'''
power=r'''$ErrorActionPreference="Stop"
$until=(Get-Date).AddSeconds(SECONDS)
while((Get-Date) -lt $until){
 $v=Get-CimInstance Win32_PerfRawData_GPUPerformanceCounters_GPUEngine
 $hits=$v|Where-Object {$_.RunningTime -gt 0 -and $_.Name -match 'engtype_(3D|Compute|Copy)'}
 $t=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
 foreach($x in $hits){Write-Output ("{0},{1},{2}" -f $t,$x.Name,$x.RunningTime)}
 Start-Sleep -Milliseconds 950
}
'''.replace('SECONDS',seconds)
remote="""import time
p=root.parent/'logs'/rid
st=json.loads((p/'status.json').read_bytes())
assert st['run']==rid and st['phase']=='boot' and st['volume']=='wsm-macos-data-g3-v10' and not st['stopped']
cid=st['container']
assert sp.check_output(['docker','inspect','--format','{{.Name}}',cid]).decode().strip()=='/'+rid
f=p/(label+'-perf.jsonl')
g=p/(label+'-engines.csv')
with f.open('xb') as fp,g.open('xb') as gp:
 ps=sp.Popen(['/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe','-NoProfile','-NonInteractive','-EncodedCommand',base64.b64encode(win.encode('utf-16le')).decode()],stdin=sp.DEVNULL,stdout=gp)
 print('sampling',p.name,time.time(),flush=True)
 sp.run(['docker','exec','-i',cid,'python3','-',seconds],input=script.encode(),stdout=fp,check=True,timeout=int(seconds)+25)
 ps.wait(timeout=20)
print('files',f.stat().st_size,g.stat().st_size,ps.returncode)
"""
link.run('rid=%r\nlabel=%r\nseconds=%r\nwin=%r\nscript=%r\n'%(runid,label,seconds,power,script)+remote)
