# SPDX-License-Identifier: GPL-3.0-or-later
# Optional x64 -> Windows ARM64 build using LLVM, an installed Windows SDK and MSVC.
[CmdletBinding()]
param(
    [string]$VCTools = $env:VCToolsInstallDir,
    [string]$Arm64Lib = '',
    [string]$LLVM = '',
    [string]$SDK = '',
    [string]$Version = ''
)
$ErrorActionPreference='Stop'
if (!$VCTools) { throw 'Pass -VCTools (MSVC toolset root) or start a VS Developer shell.' }
$VCTools=(Resolve-Path -LiteralPath $VCTools).Path
if (!$Arm64Lib) { $Arm64Lib=Join-Path $VCTools 'lib\arm64' }
if (!$LLVM) { $LLVM=Join-Path $VCTools '..\..\Llvm\x64\bin' }
if (!$SDK) { $SDK=Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Windows Kits\10' }
if (!$Version) {
    $Version=Get-ChildItem -Directory -Path "$SDK\Include\10.*" |
        Where-Object {Test-Path -LiteralPath "$SDK\Lib\$($_.Name)\um\arm64\dxcore.lib"} |
        Sort-Object {[Version]$_.Name} -Descending | Select-Object -First 1 -ExpandProperty Name
}
$inc=Join-Path $SDK "Include\$Version"
$lib=Join-Path $SDK "Lib\$Version"
$Arm64Lib=(Resolve-Path -LiteralPath $Arm64Lib).Path
$LLVM=(Resolve-Path -LiteralPath $LLVM).Path
foreach($file in @("$LLVM\clang-cl.exe","$LLVM\lld-link.exe","$VCTools\include\vector",
    "$Arm64Lib\libcpmt.lib","$Arm64Lib\libcmt.lib","$Arm64Lib\libvcruntime.lib",
    "$inc\um\dxcore.h","$lib\um\arm64\d3d12.lib","$lib\ucrt\arm64\libucrt.lib")) {
    if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw "Missing $file" }
}
$prevInclude=$env:INCLUDE
$prevLib=$env:LIB
Push-Location (Join-Path $PSScriptRoot '..')
try {
    $env:INCLUDE="$VCTools\include;$inc\ucrt;$inc\shared;$inc\um;$inc\winrt;$inc\cppwinrt"
    $env:LIB="$Arm64Lib;$lib\ucrt\arm64;$lib\um\arm64"
    New-Item -ItemType Directory -Path build\arm64 -Force | Out-Null
    & "$LLVM\clang-cl.exe" --target=aarch64-pc-windows-msvc /nologo /std:c++17 /EHsc /O2 /W4 /MT /c /Fo:build\arm64\replay.obj runtime\replay.cpp
    if ($LASTEXITCODE) { throw "clang-cl failed $LASTEXITCODE" }
    # No legacy CRT name aliases are required by this replay.
    & "$LLVM\lld-link.exe" /nologo /nodefaultlib:oldnames.lib /machine:arm64 /subsystem:console /opt:ref /opt:icf /brepro /out:build\arm64\metald3d-replay.exe build\arm64\replay.obj d3d12.lib dxcore.lib dxguid.lib kernel32.lib
    if ($LASTEXITCODE) { throw "lld-link failed $LASTEXITCODE" }
    Get-FileHash -LiteralPath build\arm64\metald3d-replay.exe
} finally {
    $env:INCLUDE=$prevInclude
    $env:LIB=$prevLib
    Pop-Location
}
