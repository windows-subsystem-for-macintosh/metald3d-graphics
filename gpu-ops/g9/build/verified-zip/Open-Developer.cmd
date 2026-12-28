@echo off
setlocal
pushd "%~dp0" || exit /b 1
echo WSM Direct - F11 full-screen, Alt+drag move, Alt+F4 exit.
x64\WSMWindow.exe --jpeg %*
set "rc=%errorlevel%"
if not "%rc%"=="0" pause
popd
exit /b %rc%
