# SPDX-License-Identifier: GPL-3.0-or-later
[CmdletBinding()]
param(
 [ValidateSet('x64','arm64','both')][string]$Arch='both',
 [string]$Vc="C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Tools\MSVC\14.44.35207",
 [string]$Sdk="C:\Program Files (x86)\Windows Kits\10",
 [string]$SdkVersion="10.0.26100.0",
 [string]$LLVM="C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Tools\Llvm\x64\bin",
 [string]$Arm64Lib=""
)
$ErrorActionPreference='Stop'
if (!$Arm64Lib) {
 $Arm64Lib=Join-Path $Vc "lib\arm64"
 if (!(Test-Path -LiteralPath "$Arm64Lib\libcmt.lib")) {$Arm64Lib=Join-Path $PSScriptRoot "..\..\MetalD3D\build\arm64\lib"}
}
$oldInc=$env:INCLUDE
$oldLib=$env:LIB
Push-Location $PSScriptRoot
try {
 $inc="$Sdk\Include\$SdkVersion"
 $lib="$Sdk\Lib\$SdkVersion"
 $env:INCLUDE="$Vc\include;$inc\ucrt;$inc\shared;$inc\um;$inc\winrt;$inc\cppwinrt"
 foreach($type in @("x64","arm64")){
  if($Arch -ne 'both' -and $Arch -ne $type){continue}
  if($type -eq 'arm64'){$crt=$Arm64Lib;$target='aarch64-pc-windows-msvc'}else{$crt="$Vc\lib\x64";$target="x86_64-pc-windows-msvc"}
  $env:LIB="$crt;$lib\ucrt\$type;$lib\um\$type"
  [void](New-Item -Type Directory -Force -Path "build\$type")
  $obj="build\$type\main.obj";$exe="build\$type\WSMDisplay.exe"
  & "$LLVM\clang-cl.exe" "--target=$target" /nologo /std:c++17 /EHsc /O2 /W4 /MT /DUNICODE /D_UNICODE /DWINVER=0x0A00 /D_WIN32_WINNT=0x0A00 /c "/Fo$obj" "window\measure.cpp"
  if ($LASTEXITCODE) {throw "compile $type returned $LASTEXITCODE"}
  & "$LLVM\lld-link.exe" /nologo /nodefaultlib:oldnames.lib "/machine:$type" /subsystem:windows /opt:ref /opt:icf /brepro /dynamicbase /nxcompat "/out:$exe" "$obj" d3d12.lib dxgi.lib dxguid.lib winmm.lib user32.lib gdi32.lib kernel32.lib ole32.lib winhttp.lib windowscodecs.lib
  if ($LASTEXITCODE) {throw "link $type returned $LASTEXITCODE"}
  Get-FileHash -LiteralPath $exe
 }
} finally {
 $env:INCLUDE=$oldInc
 $env:LIB=$oldLib
 Pop-Location
}
