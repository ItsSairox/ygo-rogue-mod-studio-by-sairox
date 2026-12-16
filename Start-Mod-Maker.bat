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
%PY% -c "from PIL import Image" >nul 2>nul
if errorlevel 1 (
 echo Pillow is required for pictures. Install with: %PY% -m pip install Pillow
 pause
 exit /b 1
)
echo Starting the Mod Maker. It opens in your browser; keep this window open while you use it.
%PY% -B "%~dp0modloader\maker\server.py" %*
if errorlevel 1 pause
