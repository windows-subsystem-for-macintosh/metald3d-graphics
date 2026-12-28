# SPDX-License-Identifier: GPL-3.0-or-later
"""Retire only our tester binaries whose content matches the original launch receipt."""
from interactive import HERE,runps,prefix,link
import json
if __name__=='__main__':
    receipt=(HERE/'receipts/cleanup.txt').read_text()
    assert 'pending=0' in receipt and 'clients=0' in receipt
    records=[]
    for name in ('mb-info-01','mb-view-01','mb-view-02','mb-direct-01','mb-direct-02','mb-direct-03'):
        d=json.loads((HERE/'receipts'/(name+'.launch.json')).read_bytes())
        assert d['name']==name and len(d['sha256'])==64
        records.append((name,d['sha256']))
    values=','.join("@{n='%s';h='%s'}"%(n,h) for n,h in records)
    code="""$items=@(%s);$root=Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'WSM\\WindowChecks';if(@(Get-Process WSMDisplay -ErrorAction SilentlyContinue).Count -gt 0){throw 'tester is running'};foreach($it in $items){$path=Join-Path (Join-Path $root $it.n) 'WSMDisplay.exe';if((Test-Path -LiteralPath $path -PathType Leaf) -and (Get-FileHash -LiteralPath $path).Hash -eq $it.h){Remove-Item -LiteralPath $path;Write-Output ('retired '+$it.n)}};exit 0"""%values
    print(runps(code))
    link.run("""for n,h in %r:
    p=safe('window-checks/'+n+'/WSMDisplay.exe')
    if p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==h:p.chmod(0o600)
"""%records)
