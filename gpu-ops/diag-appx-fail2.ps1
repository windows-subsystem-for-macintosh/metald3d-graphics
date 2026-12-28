# Full error details for the AppX failure (runs on the MateBook)
Write-Output "=== ERROR-LEVEL LOG ENTRIES ==="
Get-AppPackageLog -ActivityID 9360a210-9429-0006-9d09-6a932994dd01 2>&1 |
  Where-Object { $_.LevelDisplayName -match "错误|Error" -or $_.Level -le 2 } |
  ForEach-Object { Write-Output ("--- id=" + $_.Id + " level=" + $_.LevelDisplayName); Write-Output $_.Message }
Write-Output "=== APPXSVC STATE ==="
Get-Service AppXSvc | Select-Object Name,Status,StartType | Format-Table -AutoSize
Write-Output "=== WINDOWSAPPS ACL ==="
try {
  $acl = Get-Acl "C:\Program Files\WindowsApps"
  $acl.Access | Select-Object IdentityReference,FileSystemRights,AccessControlType | Format-Table -AutoSize
} catch { Write-Output ("ACL READ FAIL: " + $_.Exception.Message) }
Write-Output "=== DIAG12_DONE ==="