@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "rc=1"
pushd "%~dp0"
if errorlevel 1 goto done
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PYTHONNOUSERSITE=1"
set "compiler="
if not exist "windows\build_windows.py" goto missing
if not exist "release_info.py" goto missing
for %%V in (3.13 3.14 3.12 3.11 3.15) do (
    call :probe "py" -%%V
    if defined compiler goto build
)
for %%V in (313 314 312 311 315) do (
    call :probe "%LocalAppData%\Programs\Python\Python%%V\python.exe"
    if defined compiler goto build
    call :probe "%ProgramFiles%\Python%%V\python.exe"
    if defined compiler goto build
    call :probe "%SystemDrive%\Python%%V\python.exe"
    if defined compiler goto build
)
call :probe "python"
if defined compiler goto build
echo Instala Python 3.13 x64 con Tcl/Tk y pip desde https://www.python.org/downloads/windows/
goto finish

:probe
"%~1" %2 -c "import sys,sysconfig,venv,ensurepip,tkinter; tkinter.Tcl(); sys.exit(not (sysconfig.get_platform()=='win-amd64' and (3,11) <= sys.version_info[:2] <= (3,15)))" >nul 2>&1
if errorlevel 1 exit /b 1
set "compiler=%~1"
set "version_arg=%2"
exit /b 0

:build
"%compiler%" %version_arg% -c "from release_info import VERSION; from updater import version_key; version_key(VERSION); print('Compilando UN5 Netplay', VERSION)"
if errorlevel 1 goto finish
"%compiler%" %version_arg% "windows\build_windows.py" %*
if errorlevel 1 goto finish
"%compiler%" %version_arg% -c "import hashlib,pathlib,sys; p=pathlib.Path('dist/UN5-Netplay-Windows-x64.exe'); sys.exit(hashlib.sha256(p.read_bytes()).hexdigest()!=p.with_suffix('.exe.sha256').read_text().split()[0])"
if errorlevel 1 goto finish
echo SHA-256 verificado. Archivos en "%CD%\dist"
set "rc=0"
goto finish

:missing
echo Coloca build.bat junto a build.sh en la carpeta del proyecto completo.
:finish
popd
:done
if not "%rc%"=="0" echo No se completo la compilacion. Revisa los mensajes anteriores.
if "%~1"=="" pause
exit /b %rc%
