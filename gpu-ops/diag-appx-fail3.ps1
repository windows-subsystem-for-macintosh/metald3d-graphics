# Fix attempts for the AppX staging failure (runs on the MateBook)
Write-Output "=== SERVICES ==="
Get-Service TrustedInstaller,AppXSvc,ClipSVC | Select-Object Name,Status,StartType | Format-Table -AutoSize
Write-Output "=== RESTART APPXSVC ==="
Restart-Service AppXSvc -Force -ErrorAction SilentlyContinue
Get-Service AppXSvc | Select-Object Name,Status | Format-Table -AutoSize
Write-Output "=== RELEASE ASSETS ==="
$rel = Invoke-RestMethod -Uri "https://api.github.com/repos/microsoft/WSL/releases/latest" -UseBasicParsing
$rel.assets | ForEach-Object { Write-Output ($_.name + "  " + $_.size) }
Write-Output "=== VERBOSE RETRY ==="
try {
  Add-AppxPackage -Path "$env:USERPROFILE\wsl.msixbundle" -Verbose -ErrorAction Stop 2>&1 | Select-Object -Last 8
  Write-Output "RETRY_OK"
} catch {
  Write-Output ("RETRY_FAIL: " + $_.Exception.Message)
}
Write-Output "=== DIAG13_DONE ==="