# SPDX-License-Identifier: GPL-3.0-or-later
[CmdletBinding()]
param([Parameter(Mandatory)][string]$Cache, [string]$DXC='')
$ErrorActionPreference='Stop'
if (!$DXC) {
    $sdk=Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Windows Kits\10\bin'
    $DXC=Get-ChildItem -Path "$sdk\10.*\x64\dxc.exe" | Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
}
$dir=(Resolve-Path -LiteralPath $Cache).Path
$src=Get-ChildItem -LiteralPath $dir -File -Filter '*.hlsl'
$ok=0
$bad=0
foreach($f in $src){
    if($f.Name -cnotmatch '^([a-f0-9]{64})\.(vs|ps)\.hlsl$'){throw 'Bad shader filename'}
    $k=$Matches[1]
    $profile=$Matches[2]+'_6_0'
    $out=Join-Path $dir ($k+'.dxil')
    $errfile=Join-Path $dir ($k+'.err')
    if (!(Test-Path -LiteralPath (Join-Path $dir ($k+'.bind')))) {throw 'Missing metadata'}
    $old=$ErrorActionPreference
    $ErrorActionPreference='Continue'
    & $DXC -T $profile -E main -Ges -Gis -O3 -Qstrip_debug -Qstrip_reflect -Fo ($out+'.part') $f.FullName > $errfile 2>&1
    $rc=$LASTEXITCODE
    $ErrorActionPreference=$old
    if ($rc -ne 0) {
        if(Test-Path -LiteralPath $out) {throw "Old $k found after compile error, use a clean output directory"}
        $bad++
        if ($bad -lt 3){Get-Content $errfile|Select-Object -First 7}
    } else {
        Move-Item -LiteralPath ($out+'.part') -Destination $out -Force
        $ok++
    }
}
"Compiled $ok, skipped $bad"
if(!$ok -or $bad){exit 1}
