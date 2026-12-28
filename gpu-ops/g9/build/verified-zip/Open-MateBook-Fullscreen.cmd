@echo off
setlocal
pushd "%~dp0" || exit /b 1
echo WSM Direct - F11 full-screen, Alt+drag move, Alt+F4 exit.
arm64\WSMWindow.exe --matebook --fullscreen %*
set "rc=%errorlevel%"
if not "%rc%"=="0" pause
popd
exit /b %rc%
