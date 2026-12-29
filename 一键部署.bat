@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    python -c "import sys; sys.exit(sys.version_info < (3,12))" >nul 2>&1
    if errorlevel 1 (
        echo Please install Python 3.12 or later and add it to PATH.
        pause
        exit /b 1
    )
    python -m venv .venv
    if errorlevel 1 goto fail
)
".venv\Scripts\python.exe" -c "import sys; sys.exit(sys.version_info < (3,12))"
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip install -e "services/api[desktop]"
if errorlevel 1 goto fail
if not exist ".env" if not exist "guiyin.db" (
    ".venv\Scripts\python.exe" -c "import secrets; from pathlib import Path; f=Path('.env').open('x',encoding='utf-8'); f.write('APP_SECRET_KEY='+secrets.token_urlsafe(48)+'\n'); f.close()"
    if errorlevel 1 goto fail
)
echo Ready. Open the desktop or browser CMD file.
pause
exit /b 0

:fail
echo Setup failed. Check Python, the virtual environment and pip output. No existing environment was removed.
pause
exit /b 1
