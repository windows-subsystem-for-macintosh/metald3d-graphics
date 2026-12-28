# G0.4 Windows-side Vulkan probe (runs on MateBook Windows, ARM64)
$ErrorActionPreference = 'SilentlyContinue'
Write-Output "=== OS ==="
$os = Get-CimInstance Win32_OperatingSystem
Write-Output ("{0} Build {1} {2}" -f $os.Caption, $os.BuildNumber, $os.OSArchitecture)
Write-Output "=== GPU ==="
Get-CimInstance Win32_VideoController | ForEach-Object {
  Write-Output ("{0} | drv {1} | {2}" -f $_.Name, $_.DriverVersion, $_.InfFilename)
}
Write-Output "=== REG Khronos Vulkan Drivers (64/32/Arm views) ==="
foreach ($view in @([Microsoft.Win32.RegistryHive]::LocalMachine)) {
  foreach ($v in @('Registry64','Registry32','RegistryArm64')) {
    try {
      $base = [Microsoft.Win32.RegistryKey]::OpenBaseKey($view, [Microsoft.Win32.RegistryView]::$v)
      $k = $base.OpenSubKey('SOFTWARE\Khronos\Vulkan\Drivers')
      if ($k) {
        Write-Output ("--- {0} ---" -f $v)
        foreach ($n in $k.GetValueNames()) { Write-Output ("{0} = {1}" -f $n, $k.GetValue($n)) }
      } else {
        Write-Output ("--- {0} : (no key) ---" -f $v)
      }
      $base.Dispose()
    } catch { Write-Output ("--- {0} : ERROR {1} ---" -f $v, $_.Exception.Message) }
  }
}
Write-Output "=== Vulkan-1.dll ==="
foreach ($p in @('C:\Windows\System32\Vulkan-1.dll','C:\Windows\SysWOW64\Vulkan-1.dll')) {
  if (Test-Path $p) {
    $fi = Get-Item $p
    Write-Output ("{0} EXISTS size={1} ver={2}" -f $p, $fi.Length, $fi.VersionInfo.FileVersion)
  } else { Write-Output "$p MISSING" }
}
Write-Output "=== ICD json candidates (System32 + DriverStore dirs matching vulkan/qcom/adreno) ==="
Get-ChildItem 'C:\Windows\System32' -Filter '*.json' -File | Where-Object { $_.Name -match 'vulkan|icd' } | ForEach-Object { Write-Output $_.FullName }
Get-ChildItem 'C:\Windows\System32\DriverStore\FileRepository' -Directory |
  Where-Object { $_.Name -match 'vulkan|qcom|adreno|qualcomm|gpu' } |
  ForEach-Object { Write-Output ("DIR {0}" -f $_.FullName) }
Write-Output "=== DriverStore files matching *vulkan*.json (depth-limited) ==="
Get-ChildItem 'C:\Windows\System32\DriverStore\FileRepository' -Recurse -Filter '*vulkan*' -File |
  Select-Object -First 20 | ForEach-Object { Write-Output ("{0} ({1} B)" -f $_.FullName, $_.Length) }
Write-Output "=== VulkanSDK dirs ==="
foreach ($p in @('C:\VulkanSDK')) { if (Test-Path $p) { Write-Output "$p EXISTS"; Get-ChildItem $p | ForEach-Object { Write-Output $_.Name } } else { Write-Output "$p MISSING" } }
Write-Output "=== G0_WIN_VULKAN_DONE ==="