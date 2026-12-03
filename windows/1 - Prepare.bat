@echo off
rem raw-cut launcher (Windows). Double-click to run.
setlocal
set "HERE=%~dp0"
set "ROOT=%HERE%.."
set "PY=%HERE%tools\python\python.exe"
set "NEED="
if not exist "%PY%" set "NEED=1"
if not exist "%ROOT%\models\ggml-*.bin" set "NEED=1"
if defined NEED (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%HERE%install_tools.ps1"
  if errorlevel 1 ( echo. & echo Setup failed, see above. & pause & exit /b 1 )
)
set "PATH=%HERE%tools\bin;%PATH%"
chcp 65001 >nul
"%PY%" -I "%ROOT%\engine\rawcut.py" wizard prepare
