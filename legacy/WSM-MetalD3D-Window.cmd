@echo off
setlocal
echo [Legacy] Archived WSM bridge; not the native Reims backend.
pushd "%~dp0.." || exit /b 1
echo WSM Direct ^| D3D12 borderless window ^| F11 full-screen ^| Alt+F4 exit
echo Use --attach to join an existing session; --server-only for the ARM64 viewer.
wsl.exe -d Ubuntu-24.04 -- python3 -B gpu-ops/g9/window_host.py %*
set "rc=%errorlevel%"
popd
exit /b %rc%
