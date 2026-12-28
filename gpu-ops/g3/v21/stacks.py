#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Retrieve metadata only via the project's SIGPWR stack diagnostic."""
from pathlib import Path
import subprocess as sp,json,sys,re,base64
import launch_wsl as l
name=sys.argv[1]
assert re.fullmatch('wsm-g3-v[0-9]{2}-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}',name)
suffix=sys.argv[2]
assert re.fullmatch('[a-z0-9-]{1,30}',suffix)
cmd=['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10',l.REMOTE]
assert sp.check_output([*cmd,'hostname'],stdin=sp.DEVNULL).decode().strip().upper()==l.EXPECTED
targets=sys.argv[3:]
allowed={'Finder','WindowServer','loginwindow','Dock','WindowManager','ControlCenter','SystemUIServer','WallpaperAgent','tccd','trustd','lsd','cfprefsd','runningboardd','containermanage','coreservicesd','launchservicesd','talagentd','securityd','fontd','iconservicesd','UserEventAgent','launchd','pboard','syspolicyd'}
assert targets and set(targets)<=allowed
sample=r"""
from pathlib import Path
import signal,os,re,sys,time
for name in sys.argv[1:]:
 for p in Path('/proc').glob('[0-9]*'):
  try:
   if (p/'comm').read_text().strip()!=name:continue
   fd=os.pidfd_open(int(p.name))
   try:
    st=(p/'status').read_text()
    mask=int(re.search(r'^SigCgt:\s*([0-9a-fA-F]+)',st,re.M)[1],16)
    if ((mask & (1<<29)) and (p/'comm').read_text().strip()==name and
        (p/'exe').samefile('/usr/local/bin/ikernel') and signal.SIGPWR==30):
     signal.pidfd_send_signal(fd,30)
     print(name,p.name,'sampled',file=sys.stderr)
     time.sleep(.95)
   finally:os.close(fd)
  except OSError:pass
"""
code=r"""
import json,threading,time,re,subprocess as sp
from pathlib import Path
assert Path.home().name.lower()=='huawei'
p=Path.home()/'wsm/logs'/name
st=json.loads((p/'status.json').read_text())
assert st['stopped']==False and st['run']==p.name and st['volume']=='wsm-macos-data-g3-v10'
cid=st['container']
assert sp.check_output(['docker','inspect','--format','{{.Name}}',cid]).decode().strip()=='/'+name
attached=sp.Popen(['docker','attach','--sig-proxy=false','--no-stdin',cid],stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.STDOUT)
def read():
 for raw in attached.stdout:
  if len(raw)>2048 or not raw.isascii():continue
  x=raw.decode().strip()
  if re.fullmatch(r'frame +\d+ (0x[0-9a-f]+|0)',x):print(x)
  elif (m:=re.fullmatch(r'ikernel: thread (\d+) \((?:\S*/)?([\w.-]+) pid (\d+)\): (in a call|running) pc (0x[0-9a-f]+|0) lr (0x[0-9a-f]+|0) x16 (-?\d+) .*',x)):
   print('thread',' '.join(m.groups()))
  elif re.fullmatch(r'fs15 pid=[0-9]+ (?:[a-z]+=-?[0-9]+ ){10}acc=-?[0-9]+ probe=-?[0-9]+',x) and 'err=9' in x:print(x)
thread=threading.Thread(target=read,daemon=True)
thread.start()
try:
 time.sleep(.7)
 assert attached.poll() is None
 sp.run(['docker','exec','-i',cid,'python3','-',*targets],input=sample.encode(),check=True,timeout=40)
 time.sleep(.7)
finally:
 attached.kill()  # only the diagnostic attach client; signal forwarding is off
 attached.wait(timeout=8)
 thread.join(timeout=2)
"""
header='name=%r\ntargets=%r\nsample=%r\n'%(name,targets,sample)
data=sp.check_output([*cmd,'wsl.exe','-d','Ubuntu-24.04','--','python3','-'],input=(header+code).encode(),timeout=70)
out=l.ROOT/'wsm-logs'/name/('stack-'+suffix+'.txt')
out.open('xb').write(data)
print(out,len(data))
print('\n'.join(x for x in data.decode().splitlines() if x.startswith('thread '))[:1600])
