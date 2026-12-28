# SPDX-License-Identifier: GPL-3.0-or-later
$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try{
  $dxc='C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64\dxc.exe'
  if(-not (Test-Path $dxc)){$dxc=(Get-Command dxc.exe).Source}
  & $dxc -T cs_6_0 -E main -O3 -Fo panel.dxil panel.hlsl
  if($LASTEXITCODE){throw "DXC failed $LASTEXITCODE"}
  Get-FileHash panel.dxil
} finally { Pop-Location }
