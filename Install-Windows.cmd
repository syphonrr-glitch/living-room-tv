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
rem Do not search the downloaded folder for a Python executable.
pushd "%SystemRoot%\System32" || exit /b 1
set "runtime="
set "version="
set "probe=import sys,venv;sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,14) and sys.maxsize > 2**32 else 1)"
for %%V in (3.12 3.14 3.13 3.11 3.10) do (
    if not defined runtime (
        python%%V.exe -I -c "%probe%" >nul 2>&1 && set "runtime=python%%V.exe"
    )
    if not defined runtime (
        py.exe -%%V -I -c "%probe%" >nul 2>&1 && (
            set "runtime=py.exe"
            set "version=-%%V"
        )
    )
)
if not defined runtime (
    python.exe -I -c "%probe%" >nul 2>&1 && set "runtime=python.exe"
)
if not defined runtime (
    popd
    echo Install 64-bit Python 3.12, then reopen setup.
    echo   winget install -e --id Python.Python.3.12
    if "%~1"=="" pause
    exit /b 3
)
for %%P in (%runtime%) do set "chosen=%%~$PATH:P"
popd
if not defined chosen exit /b 3
echo Using "%chosen%" %version%
if /i "%~1"=="--build" (
    "%chosen%" %version% -I "%~dp0installer\build.py" --exe-only
) else (
    "%chosen%" %version% -I "%entry%" %*
)
set "result=%errorlevel%"
if not "%result%"=="0" echo Setup stopped. Check the error above and Windows Security.
if "%~1"=="" pause
exit /b %result%
