@echo off
setlocal EnableExtensions DisableDelayedExpansion
if not exist "%~dp0Install-Windows.cmd" (
    echo Extract the entire source ZIP before building.
    if "%~1"=="" pause
    exit /b 1
)
call "%~dp0Install-Windows.cmd" --check
if errorlevel 1 goto failed
call "%~dp0Install-Windows.cmd" --build
if errorlevel 1 goto failed
echo Built "%~dp0dist\LivingRoom-Setup.exe"
if "%~1"=="" pause
exit /b 0
:failed
echo No installer was released. Check the error above.
if "%~1"=="" pause
exit /b 1
