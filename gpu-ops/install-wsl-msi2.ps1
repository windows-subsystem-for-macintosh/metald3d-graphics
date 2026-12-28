# Detached WSL MSI download (curl resume) + install, logging to a file (runs on the MateBook)
$ProgressPreference = "SilentlyContinue"
$log = "$env:USERPROFILE\wsl-msi-install.log"
$msi = "$env:USERPROFILE\wsl-3.0.5.arm64.msi"
$url = "https://github.com/microsoft/WSL/releases/download/3.0.5/wsl.3.0.5.0.arm64.msi"
$want = 341422080
"=== START $(Get-Date -Format o) ===" | Out-File $log -Append
for ($i = 1; $i -le 4; $i++) {
  $sz = 0
  if (Test-Path $msi) { $sz = (Get-Item $msi).Length }
  if ($sz -ge $want) { break }
  "--- attempt $i (have $sz of $want) ---" | Out-File $log -Append
  & curl.exe -L -C - -sS --retry 3 -o $msi $url 2>&1 | Out-File $log -Append
  "curl rc=$LASTEXITCODE" | Out-File $log -Append
  Start-Sleep -Seconds 5
}
$sz = 0
if (Test-Path $msi) { $sz = (Get-Item $msi).Length }
"final size=$sz" | Out-File $log -Append
if ($sz -lt $want) { "=== DOWNLOAD INCOMPLETE ===" | Out-File $log -Append; exit 1 }
"=== MSIEXEC ===" | Out-File $log -Append
$p = Start-Process msiexec -ArgumentList '/i', "`"$msi`"", '/qn', '/norestart', '/L*v', "$env:USERPROFILE\wsl-msi.log" -Wait -PassThru
"msiexec exit=$($p.ExitCode)" | Out-File $log -Append
Get-Content "$env:USERPROFILE\wsl-msi.log" -Tail 4 | Out-File $log -Append
"=== WSL STATE ===" | Out-File $log -Append
(wsl.exe --status 2>&1 | Out-String) | Out-File $log -Append
(wsl.exe -l -v 2>&1 | Out-String) | Out-File $log -Append
"=== DONE $(Get-Date -Format o) ===" | Out-File $log -Append