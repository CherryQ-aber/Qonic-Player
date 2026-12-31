@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONNOUSERSITE=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PATH=%CD%\.venv\Lib\site-packages\PySide6;%CD%\.venv\Scripts;%PATH%"
".venv\Scripts\python.exe" -B -X utf8 -u -m scripts.release.installer %*
set "RESULT=%errorlevel%"
if not defined QONIC_BUILD_UNATTENDED pause
exit /b %RESULT%
