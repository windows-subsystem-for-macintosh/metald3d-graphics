# Install WSL via the MSI (bypasses AppX staging) (runs on the MateBook)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$msi = "$env:USERPROFILE\wsl-3.0.5.arm64.msi"
if (-not (Test-Path $msi) -or (Get-Item $msi).Length -lt 341422080) {
  Write-Output "=== DOWNLOAD MSI ==="
  Invoke-WebRequest -Uri "https://github.com/microsoft/WSL/releases/download/3.0.5/wsl.3.0.5.0.arm64.msi" -OutFile $msi -UseBasicParsing
  Write-Output ("SIZE: " + (Get-Item $msi).Length)
} else {
  Write-Output "MSI already present"
}
Write-Output "=== MSIEXEC INSTALL (quiet, logged) ==="
$p = Start-Process msiexec -ArgumentList '/i', "`"$msi`"", '/qn', '/norestart', '/L*v', "$env:USERPROFILE\wsl-msi.log" -Wait -PassThru
Write-Output ("MSIEXEC EXIT: " + $p.ExitCode)
Get-Content "$env:USERPROFILE\wsl-msi.log" -Tail 6
Write-Output "=== WSL STATE AFTER ==="
wsl.exe --status 2>&1 | Out-String
wsl.exe -l -v 2>&1 | Out-String
Write-Output "=== MSI_DONE ==="