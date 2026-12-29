@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not "%~1"=="" if /i not "%~1"=="--check" (
  echo Usage: WSM-MetalD3D.cmd [--check] 1>&2
  popd
  exit /b 2
)
if defined WSM_TAHOE_ROOT set "WSLENV=WSM_TAHOE_ROOT/u:%WSLENV%"
echo MetalD3D - Reims native D3D12 - guest buffer blit checks
wsl.exe -d Ubuntu-24.04 -- python3 -B reims/tahoe.py --metal-check
if errorlevel 1 goto done
wsl.exe -d Ubuntu-24.04 -- python3 -B reims/tahoe.py --metal-copy-check
:done
set "rc=%errorlevel%"
popd
exit /b %rc%
