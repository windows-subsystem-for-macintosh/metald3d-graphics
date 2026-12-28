# G0.4 deep Windows-side Vulkan check (MateBook Windows, ARM64)
$ErrorActionPreference = 'SilentlyContinue'
Write-Output "=== DriverStore Vulkan*.dll search ==="
Get-ChildItem 'C:\Windows\System32\DriverStore\FileRepository' -Recurse -Filter 'Vulkan*.dll' -File |
  Select-Object -First 10 | ForEach-Object { Write-Output ("{0} ({1} B)" -f $_.FullName, $_.Length) }
Write-Output "=== oem106.inf vulkan mentions ==="
Select-String -Path 'C:\Windows\INF\oem106.inf' -Pattern 'vulkan' |
  Select-Object -First 10 | ForEach-Object { Write-Output $_.Line.Trim() }
Write-Output "=== vulkan json under System32 (recursive) ==="
& cmd /c "where /r C:\Windows\System32 vulkan*.json 2>nul"
Write-Output "=== DriverStore qcom/oem dirs ==="
Get-ChildItem 'C:\Windows\System32\DriverStore\FileRepository' -Directory |
  Where-Object { $_.Name -match 'oem|qcm|qcom|adreno' } |
  Select-Object -First 15 | ForEach-Object { Write-Output $_.Name }
Write-Output "=== G0_WIN_VULKAN2_DONE ==="