# SPDX-License-Identifier: GPL-3.0-or-later
"""Retire exactly one finished interactive test registration, verify the original refresh."""
from interactive import runps,prefix,HERE
import re,sys,time
name=sys.argv[1]
assert re.fullmatch('mb-direct-[0-9]{2}',name)
s=runps(prefix(name)+r"""$t=Get-ScheduledTask -TaskName $task;$f=Join-Path $dir 'WSMDisplay.exe';if($t.Actions.Execute -ne $f -or $t.State -eq 'Running'){throw 'task active or incorrect action'};$q=Get-ScheduledTaskInfo -TaskName $task;Write-Output ('result='+$q.LastTaskResult);Unregister-ScheduledTask -TaskName $task -Confirm:$false;$still=@(Get-ScheduledTask -TaskName 'WSM-WindowCheck-mb-*' -ErrorAction SilentlyContinue);Write-Output ('pending='+$still.Count);$video=Get-CimInstance Win32_VideoController | Where-Object Name -like '*Adreno*';Write-Output ('internal_hz='+$video.CurrentRefreshRate);Write-Output ('clients='+@(Get-Process WSMDisplay,WSMWindow -ErrorAction SilentlyContinue).Count);exit 0""")
print(s)
(HERE/'receipts/cleanup.txt').write_text(s+'\n')
assert all(x in s for x in ('result=0','pending=0','internal_hz=60','clients=0'))
