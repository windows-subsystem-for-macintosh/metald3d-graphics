@echo off
setlocal
echo [Legacy] Archived WSM bridge; not the native Reims backend.
pushd "%~dp0.." || exit /b 1
echo WSM - Adreno D3D12 scanout / Lavapipe Metal rendering
echo Local viewer http://127.0.0.1:18081/  -  one isolated session up to 30 min
wsl.exe -d Ubuntu-24.04 -- python3 -B gpu-ops/g3/v26/start_desktop.py %*
set "rc=%errorlevel%"
popd
exit /b %rc%
