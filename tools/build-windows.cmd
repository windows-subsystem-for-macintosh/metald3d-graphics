@echo off
rem SPDX-License-Identifier: GPL-3.0-or-later
setlocal
pushd "%~dp0.."
if not exist "build" mkdir "build"
where cl.exe >nul 2>&1
if errorlevel 1 (
    echo Use an x64 or ARM64 Visual Studio Developer Command Prompt with Windows SDK.
    popd
    exit /b 2
)
cl.exe /nologo /std:c++17 /EHsc /O2 /W4 /MT /Fo:build\replay.obj /Fe:build\metald3d-replay.exe runtime\replay.cpp /link d3d12.lib dxcore.lib dxguid.lib
set rc=%errorlevel%
popd
exit /b %rc%
