# Diagnose the Add-AppxPackage failure (runs on the MateBook)
Write-Output "=== TOKEN ELEVATION ==="
whoami /groups | Select-String "Elevation|Administrators|S-1-16"
Write-Output "=== APP PACKAGE LOG ==="
Get-AppPackageLog -ActivityID 9360a210-9429-0006-9d09-6a932994dd01 2>&1 | Select-Object -Last 30
Write-Output "=== WINDOWSAPPS ACL ==="
$acl = Get-Acl "C:\Program Files\WindowsApps" 2>&1
if ($acl) { $acl.Access | Select-Object IdentityReference,FileSystemRights,AccessControlType | Format-Table -AutoSize } else { Write-Output ("ACL READ FAIL: " + $acl) }
Write-Output "=== PACKAGES DIR ==="
Test-Path "$env:LOCALAPPDATA\Packages"
Write-Output "=== DIAG11_DONE ==="