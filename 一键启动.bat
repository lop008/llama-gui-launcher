@echo off
title LLama Launcher - One Click Start
cd /d "%~dp0"

rem ==========================================================
rem 1) Standalone build: run the exe sitting next to this file.
rem    v0.6.8+ ships one fixed name, LLama-Launcher.exe, so that
rem    desktop shortcuts keep working across releases. Older build
rem    names (LLama(name)-win-x64.exe) are still matched for one
rem    major version. x64 is tried first on purpose: an arm64 build
rem    may sit in the same folder and must not win by alphabetical
rem    order. x64 first; ARM64 launcher script has been removed.
rem ==========================================================
setlocal enabledelayedexpansion
set "APP_EXE="
rem 1) unified name (v0.6.8+): LLama-Launcher.exe, single-file build
if exist "%~dp0LLama-Launcher.exe" set "APP_EXE=%~dp0LLama-Launcher.exe"
rem 2) unified portable folder (v0.6.8+)
if not defined APP_EXE if exist "%~dp0LLama-Launcher-portable\LLama-Launcher.exe" (
    set "APP_EXE=%~dp0LLama-Launcher-portable\LLama-Launcher.exe"
)
rem 3) legacy x64 single-file exe (v0.6.7 and older; kept for one major version)
if not defined APP_EXE for %%F in ("%~dp0LLama*win-x64*.exe") do if not defined APP_EXE set "APP_EXE=%%~fF"
rem 4) legacy x64 portable folder, one level down
if not defined APP_EXE for /D %%D in ("%~dp0*win-x64-portable*") do if not defined APP_EXE (
    for %%F in ("%%~fD\LLama*.exe") do if not defined APP_EXE set "APP_EXE=%%~fF"
)
rem 5) anything else that looks like the launcher
if not defined APP_EXE for %%F in ("%~dp0LLama*Launcher*.exe") do if not defined APP_EXE set "APP_EXE=%%~fF"
if not defined APP_EXE for %%F in ("%~dp0LLama*.exe") do (
    set "N=%%~nxF"
    if /i not "!N:~0,6!"=="llama-" if not defined APP_EXE set "APP_EXE=%%~fF"
)
endlocal & set "APP_EXE=%APP_EXE%"
if defined APP_EXE (
    start "LLamaLauncher" /D "%~dp0" "%APP_EXE%"
    exit /b
)

rem ==========================================================
rem 2) Source run: pick any Python that has PyQt6.
rem    Same-directory interpreters are preferred, then PATH.
rem ==========================================================
set "VENV_PYW=%~dp0.venv\Scripts\pythonw.exe"
set "VENV_PY=%~dp0.venv\Scripts\python.exe"
set "PORTABLE_PYW=%~dp0python\pythonw.exe"

set "PY="
call :try_py "%VENV_PYW%"
if not defined PY call :try_py "%PORTABLE_PYW%"
if not defined PY call :try_py "%~dp0pythonw.exe"
if not defined PY for %%P in (pythonw.exe) do if not defined PY call :try_py "%%~$PATH:P"

rem Self-heal: a build step may recreate .venv with only build deps,
rem so install the runtime requirements before giving up.
if not defined PY if exist "%VENV_PY%" if exist "%~dp0requirements.txt" (
    echo [setup] PyQt6 missing - installing requirements into .venv ...
    "%VENV_PY%" -m pip install --disable-pip-version-check -i https://pypi.tuna.tsinghua.edu.cn/simple -r "%~dp0requirements.txt"
    call :try_py "%VENV_PYW%"
)

if not defined PY (
    echo [ERROR] no standalone exe and no Python with PyQt6 was found.
    echo   exe      : LLama-Launcher.exe ^(or an extracted LLama-Launcher-portable folder^)
    echo   venv     : %VENV_PYW%
    echo   portable : %PORTABLE_PYW%
    echo Either drop a standalone exe next to this file, or install deps:
    echo   .venv\Scripts\python.exe -m pip install -r requirements.txt
    pause
    exit /b 1
)

start "LLamaLauncher" /D "%~dp0" "%PY%" "%~dp0main.py"
exit /b

rem ----------------------------------------------------------
:try_py
if defined PY exit /b
if not exist "%~1" exit /b
"%~1" -c "import PyQt6" >nul 2>&1
if not errorlevel 1 set "PY=%~1"
exit /b
