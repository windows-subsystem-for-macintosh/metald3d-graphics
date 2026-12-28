# SPDX-License-Identifier: GPL-3.0-or-later
"""Run one bounded, visible WSM test on this account's interactive session.
No credentials, triggers, elevated run level, service installation, or desktop switching."""
from pathlib import Path
from host import runps,link,HERE
import re,sys,hashlib,json
def local():
    base=runps("[Environment]::GetFolderPath('LocalApplicationData')")
    assert re.fullmatch(r'[A-Za-z]:\\Users\\[^\\]+\\AppData\\Local',base)
    return base+'\\WSM\\WindowChecks'
def start(name,mode):
    assert mode in ('inventory','test','measure','repeat')
    exe=HERE/'build/arm64/WSMDisplay.exe'
    raw=exe.read_bytes()
    key='window-checks/'+name
    sha=hashlib.sha256(raw).hexdigest()
    link.put(exe,key+'/WSMDisplay.exe')
    root=local()+'\\'+name
    link.run("""d=Path(sp.check_output(['wslpath','-u',%r]).decode().strip())
assert d.parts[1:4]==('mnt','c','Users') and d.name==%r and d.parent.name=='WindowChecks'
d.mkdir(exist_ok=False,parents=True)
src=safe(%r)
assert hashlib.sha256(src.read_bytes()).hexdigest()==%r
with (d/'WSMDisplay.exe').open('xb') as f:f.write(src.read_bytes())
"""%(root,name,key+'/WSMDisplay.exe',sha))
    p=r"""$id=[Security.Principal.WindowsIdentity]::GetCurrent();$shell=@(Get-CimInstance Win32_Process -Filter "Name='explorer.exe'" | Where-Object { $_.SessionId -gt 0 -and (Invoke-CimMethod -InputObject $_ -MethodName GetOwnerSid).Sid -eq $id.User.Value });if ($shell.Count -ne 1){throw 'Need exactly one interactive desktop for the WSM account'};if (Get-Process LogonUI -ErrorAction SilentlyContinue|Where-Object SessionId -eq $shell[0].SessionId){throw 'Unlock the Windows desktop before running this test'};$exe=Join-Path $dir 'WSMDisplay.exe';if ((Get-FileHash -LiteralPath $exe).Hash -ne '%s'){throw 'Checksum mismatch'};$pr=New-ScheduledTaskPrincipal -UserId $id.Name -LogonType Interactive -RunLevel Limited;$ac=New-ScheduledTaskAction -Execute $exe -Argument '--%s' -WorkingDirectory $dir;$s=New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 19);$t=New-ScheduledTask -Principal $pr -Action $ac -Settings $s;$null=Register-ScheduledTask -TaskName $task -InputObject $t;try {Start-ScheduledTask -TaskName $task;Write-Output ('Interactive session '+$shell[0].SessionId+' started: '+$task)}catch{Unregister-ScheduledTask -TaskName $task -Confirm:$false;throw}"""%(sha,mode)
    r=runps(prefix(name)+p)
    print(r)
    if 'started:' not in r:sys.exit(1)
    (HERE/'receipts'/(name+'.launch.json')).write_text(json.dumps(dict(mode=mode,sha256=sha,interactive=True,name=name)))
def prefix(name):
    return r"$task='WSM-WindowCheck-%s';$dir=Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'WSM\WindowChecks\%s';"%(name,name)
def status(name):
    print(runps(prefix(name)+r"""$t=Get-ScheduledTask -TaskName $task;$i=Get-ScheduledTaskInfo -TaskName $task;Write-Output ($t.State.ToString()+' result='+$i.LastTaskResult+' triggers='+@($t.Triggers|Where-Object {$_}).Count);if(Test-Path -LiteralPath "$dir\result.txt"){Get-Content -LiteralPath "$dir\result.txt" -Tail 7}"""))
def stop(name):
    print(runps(prefix(name)+r"""$t=Get-ScheduledTask -TaskName $task;if($t.State -eq 'Running'){Set-Content -LiteralPath "$dir\finish" -Value 'finish';Write-Output 'Requested graceful exit';}else{Unregister-ScheduledTask -TaskName $task -Confirm:$false;Write-Output 'Removed one-shot registration'}"""))
def fetch(name,file):
    assert re.fullmatch('[0-9a-z-]+[.](txt|jsonl|bmp|png|csv)',file)
    path=local()+'\\'+name+'\\'+file
    key='window-checks/'+name+'/'+file
    link.run("""p=Path(sp.check_output(['wslpath','-u',%r]).decode().strip())
assert p.parent.name==%r and p.name==%r and p.resolve()==p and p.is_file() and p.stat().st_size<=16000000
dest=safe(%r);dest.write_bytes(p.read_bytes())"""%(path,name,file,key))
    folder=HERE/'receipts'/name;folder.mkdir(exist_ok=True)
    link.get(key,folder/file)
if __name__=='__main__':
    name,op=sys.argv[1:3]
    assert re.fullmatch('mb-[a-z0-9-]{3,32}',name)
    if op=='start':start(name,sys.argv[3])
    elif op=='status':status(name)
    elif op=='cleanup':stop(name)
    elif op=='fetch':
        for f in sys.argv[3:]:fetch(name,f)
