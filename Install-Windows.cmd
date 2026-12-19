@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Living Room - Windows setup
set "entry=%~dp0installer\install.py"
echo Living Room - install from local source
echo.
if not exist "%entry%" (
    echo Extract the whole Windows ZIP, then run Install-Windows.cmd inside the extracted folder.
    echo Do not restore files blocked by Windows Security.
    if "%~1"=="" pause
    exit /b 2
)
set "ROOM_PYTHON="
call "%~dp0installer\Runtime.cmd" "%~1"
if not defined ROOM_PYTHON goto failed
echo Using "%ROOM_PYTHON%"
if /i "%~1"=="--build" (
    "%ROOM_PYTHON%" -I "%~dp0installer\build.py" --exe-only
) else if /i "%~1"=="--install" (
    "%ROOM_PYTHON%" -I "%entry%"
) else (
    "%ROOM_PYTHON%" -I "%entry%" %*
)
if not "%errorlevel%"=="0" goto failed
if "%~1"=="" pause
exit /b 0
:failed
echo Setup stopped. Check the error above and Windows Security.
if "%~1"=="" pause
exit /b 1
