@echo off
rem raw-cut launcher (Windows). Double-click to run.
setlocal
set "HERE=%~dp0"
set "ROOT=%HERE%.."
set "PY=%HERE%tools\python\python.exe"
if not exist "%PY%" set "PY=python"
set "PATH=%HERE%tools\bin;%PATH%"
chcp 65001 >nul
"%PY%" -I "%ROOT%\engine\rawcut.py" wizard prepare
