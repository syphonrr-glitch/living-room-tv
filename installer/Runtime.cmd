@echo off
rem Called by the source installer. Return the actual interpreter in ROOM_PYTHON.
setlocal EnableExtensions DisableDelayedExpansion
set "found="
set "sys=%SystemRoot%\System32"
set "probe=import ensurepip,sys,venv; assert (3,10) <= sys.version_info[:2] <= (3,14) and sys.maxsize > 2**32; print(sys.executable)"
set "result=%TEMP%\LivingRoom-python-%RANDOM%-%RANDOM%.txt"
if exist "%result%" exit /b 1
pushd "%sys%" || exit /b 1
for %%V in (3.12 3.14 3.13 3.11 3.10) do (
    if not defined found call :probe "python%%V.exe"
    if not defined found call :probe "py.exe" -%%V
)
if not defined found for %%V in (312 314 313 311 310) do (
    if not defined found call :probe "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"
    if not defined found call :probe "%ProgramFiles%\Python%%V\python.exe"
)
if not defined found for %%P in (python.exe) do if /i not "%%~$PATH:P"=="%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe" call :probe "%%~$PATH:P"
if defined found goto ready
if /i "%~1"=="--check" (
    echo Compatible 64-bit Python with venv is missing. Run setup to install Python.
    goto failed
)
if not defined LOCALAPPDATA goto failed
if not defined TEMP goto failed
echo Installing 64-bit Python 3.14.11 for this Windows account from python.org.
set "package=%TEMP%\LivingRoom-PSF-%RANDOM%-%RANDOM%"
if exist "%package%" goto failed
mkdir "%package%" || goto failed
set "file=%package%\python-3.14.11-amd64.exe"
set "hash=6151191bc5710e215e92edd214056313415330105e563c8028b78054539dabae"
"%sys%\curl.exe" --proto "=https" --proto-redir "=https" --retry 2 --location --fail --show-error -o "%file%" "https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.exe" || goto failed
"%sys%\certutil.exe" -hashfile "%file%" SHA256 > "%package%\digest.txt" || goto failed
"%sys%\findstr.exe" /x /i /c:"%hash%" "%package%\digest.txt" >nul || goto mismatch
echo Python installer verified. Waiting for setup to finish...
"%file%" /passive InstallAllUsers=0 Include_launcher=0 AssociateFiles=0 PrependPath=0 Include_pip=1 Include_test=0 Shortcuts=0
if not "%errorlevel%"=="0" goto failed
call :probe "%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
if not defined found call :probe "%LOCALAPPDATA%\Programs\Python\Python314-64\python.exe"
if not defined found call :probe "py.exe" -3.14
if not defined found goto failed
del /q "%file%" "%package%\digest.txt"
rmdir "%package%"
:ready
if exist "%result%" del /q "%result%"
popd
endlocal & set "ROOM_PYTHON=%found%" & exit /b 0

:probe
if "%~1"=="" exit /b 0
"%~1" %2 -I -c "%probe%" >"%result%" 2>nul
if not "%errorlevel%"=="0" exit /b 0
set /p "found="<"%result%"
if not exist "%found%" set "found="
exit /b 0

:mismatch
echo Python download failed SHA-256 verification. It was not run.
:failed
if exist "%result%" del /q "%result%"
popd
echo Python setup stopped. Check your internet connection or install 64-bit Python 3.12 to 3.14 with pip and venv.
exit /b 1
