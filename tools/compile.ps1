# SPDX-License-Identifier: GPL-3.0-or-later
[CmdletBinding()]
param([string]$Dir = (Join-Path $PSScriptRoot '../build/shaders'), [string]$DXC = '')
$ErrorActionPreference='Stop'
if(!$DXC) {
    $cmd=Get-Command dxc.exe -ErrorAction SilentlyContinue
    if($cmd){$DXC=$cmd.Source}
    else {
        $sdk=Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Windows Kits\10\bin'
        $DXC=Get-ChildItem -Path "$sdk\10.*\x64\dxc.exe" | Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
    }
}
if(!(Test-Path -LiteralPath $DXC)){throw 'Pass -DXC path/to/dxc.exe'}
$manifest=Get-Content -Raw -LiteralPath (Join-Path $Dir 'manifest.json') | ConvertFrom-Json
foreach($e in $manifest.translated) {
    if($e.name -cnotmatch '^[a-zA-Z_][0-9a-zA-Z_]{0,126}$' -or $e.profile -cnotmatch '^(ps|vs|cs)_6_0$'){throw 'Invalid shader manifest'}
    $inputFile=Join-Path $Dir ($e.name+'.hlsl')
    if((Get-FileHash -LiteralPath $inputFile -Algorithm SHA256).Hash -ne $e.hlsl_sha256){throw 'HLSL hash mismatch'}
    $out=Join-Path $Dir ($e.name+'.dxil')
    & $DXC -T $e.profile -E main -Ges -O3 -Fo $out $inputFile
    if($LASTEXITCODE){throw "DXC refused $($e.name) ($LASTEXITCODE)"}
    Write-Output "$($e.name) $($e.profile) $((Get-FileHash -LiteralPath $out -Algorithm SHA256).Hash)"
}
