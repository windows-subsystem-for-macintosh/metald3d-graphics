@echo off
setlocal
echo [Legacy] Archived WSM bridge; not the native Reims backend.
pushd "%~dp0.." || exit /b 1
echo WSM Fast - MetalD3D / Qualcomm Adreno / render and display
if /I "%~1"=="--stats" goto dispatch
if /I "%~1"=="--check" goto dispatch
echo Local viewer http://127.0.0.1:18081/  -  one isolated session up to 30 min
echo Ctrl+C stops only this session. Pass --manual for manual sign-in.
echo In a second terminal: WSM-MetalD3D-Fast.cmd --stats 15
:dispatch
wsl.exe -d Ubuntu-24.04 -- python3 -B gpu-ops/g3/v26/start_desktop.py --renderer adaptive --preset compact --schedule hybrid --scanout adreno --hz 60 --workers 6 %*
set "rc=%errorlevel%"
popd
exit /b %rc%
