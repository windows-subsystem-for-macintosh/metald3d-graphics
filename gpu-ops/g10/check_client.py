# SPDX-License-Identifier: GPL-3.0-or-later
"""Start the exact archived client under the interactive user, with no visible test UI."""
from interactive import local,runps,prefix,link,HERE
import hashlib,json
from zipfile import ZipFile
file=HERE/'build/arm64/WSMWindow.exe'
sha=hashlib.sha256(file.read_bytes()).hexdigest()
with ZipFile(HERE.parents[1]/'wsm-logs/WSM-MateBook-G10.zip') as z:assert z.read('arm64/WSMWindow.exe')==file.read_bytes()
name='mb-client-check'
src='window-checks/'+name+'/WSMWindow.exe'
link.put(file,src)
d=local()+'\\'+name
link.run("""p=Path(sp.check_output(['wslpath','-u',%r]).decode().strip())
assert p.name=='mb-client-check' and p.parent.name=='WindowChecks'
p.mkdir(parents=True,exist_ok=False)
with (p/'WSMWindow.exe').open('xb') as f:f.write(safe(%r).read_bytes())
"""%(d,src))
code=r"""$id=[Security.Principal.WindowsIdentity]::GetCurrent();$shell=@(Get-CimInstance Win32_Process -Filter "Name='explorer.exe'"|Where-Object { $_.SessionId -gt 0 -and (Invoke-CimMethod -InputObject $_ -MethodName GetOwnerSid).Sid -eq $id.User.Value });if($shell.Count -ne 1){throw 'interactive user'};$exe=Join-Path $dir 'WSMWindow.exe';if((Get-FileHash -LiteralPath $exe).Hash -ne '%s'){throw 'client digest'};$p=New-ScheduledTaskPrincipal -UserId $id.Name -LogonType Interactive -RunLevel Limited;$ac=New-ScheduledTaskAction -Execute $exe -Argument '--matebook --check --seconds 12' -WorkingDirectory $dir;$s=New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 1);$t=New-ScheduledTask -Principal $p -Action $ac -Settings $s;$null=Register-ScheduledTask -TaskName $task -InputObject $t;try{Start-ScheduledTask -TaskName $task;Start-Sleep -Seconds 2;for($i=0;$i -lt 22 -and (Get-ScheduledTask -TaskName $task).State -eq 'Running';$i++){Start-Sleep -Seconds 1}; $q=Get-ScheduledTaskInfo -TaskName $task;Write-Output ('client-exit='+$q.LastTaskResult+' session='+$shell[0].SessionId+' started='+$q.LastRunTime)}finally{Unregister-ScheduledTask -TaskName $task -Confirm:$false}"""%sha
s=runps(prefix(name)+code)
print(s)
(HERE/'receipts/client-check.json').write_text(json.dumps(dict(sha256=sha,command='WSMWindow.exe --matebook --check --seconds 12',result=s)))
assert 'client-exit=0 session=1' in s
