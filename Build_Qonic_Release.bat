@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONNOUSERSITE=1"
set "PYTHONDONTWRITEBYTECODE=1"
set "PATH=%CD%\.venv\Lib\site-packages\PySide6;%CD%\.venv\Scripts;%PATH%"
".venv\Scripts\python.exe" -B -X utf8 -u -m scripts.release.build %*
if errorlevel 1 (
    echo Build failed. See messages above. Previous outputs are unchanged.
    if not defined QONIC_BUILD_UNATTENDED pause
    exit /b 1
)
exit /b 0
