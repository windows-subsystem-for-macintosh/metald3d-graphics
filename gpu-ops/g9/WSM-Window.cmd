@echo off
setlocal
pushd "%~dp0" || exit /b 1
echo WSM Direct - F11 or Alt+Enter: fullscreen. Alt+drag: move. Alt+F4: close.
echo Ctrl maps to Command. The guest stays running when this window closes.
WSMWindow.exe %*
set "rc=%errorlevel%"
popd
exit /b %rc%
