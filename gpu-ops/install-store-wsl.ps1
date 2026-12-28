# Install Store WSL from the GitHub release (runs on the MateBook)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
Write-Output "=== LATEST WSL RELEASE ==="
$rel = Invoke-RestMethod -Uri "https://api.github.com/repos/microsoft/WSL/releases/latest" -UseBasicParsing
Write-Output ("TAG: " + $rel.tag_name)
$asset = $rel.assets | Where-Object { $_.name -like "*.msixbundle" } | Select-Object -First 1
if (-not $asset) { Write-Output "NO MSIXBUNDLE ASSET"; exit 1 }
Write-Output ("ASSET: " + $asset.name)
Write-Output ("URL: " + $asset.browser_download_url)
$out = "$env:USERPROFILE\wsl.msixbundle"
Write-Output "=== DOWNLOAD ==="
Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $out -UseBasicParsing
Write-Output ("SIZE: " + (Get-Item $out).Length)
Write-Output "=== ADD-APPXPACKAGE ==="
try {
  Add-AppxPackage -Path $out
  Write-Output "ADD_OK"
} catch {
  Write-Output ("ADD_FAIL: " + $_.Exception.Message)
}
Write-Output "=== VERIFY ==="
Get-AppxPackage | Where-Object { $_.Name -like "*Linux*" -or $_.Name -like "*WSL*" } | Select-Object Name,Version | Format-Table -AutoSize
Write-Output "=== PS1_DONE ==="