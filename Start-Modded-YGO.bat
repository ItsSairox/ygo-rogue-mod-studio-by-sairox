@echo off
setlocal
cd /d "%~dp0"
set "PY="
if exist "%~dp0python\python.exe" set PY="%~dp0python\python.exe"
if not defined PY (where py >nul 2>nul && set "PY=py -3")
if not defined PY (where python >nul 2>nul && set "PY=python")
if not defined PY (
 echo Python 3.11+ is required. Install Python and run again.
 pause
 exit /b 1
)
%PY% -B "%~dp0modloader\launcher.py" --build %*
if errorlevel 1 pause
