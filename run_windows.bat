@echo off
chcp 65001 >nul
cd /d "%~dp0"
title LabFlow
set "PYTHONUTF8=1"

if not exist ".venv\Scripts\python.exe" (
    echo [LabFlow] Virtual environment not found. Creating .venv ...
    python -m venv .venv
    if errorlevel 1 goto :error
)

".venv\Scripts\python.exe" -c "import fastapi, uvicorn, sqlalchemy, pydantic, jinja2, itsdangerous, httpx" >nul 2>&1
if errorlevel 1 (
    echo [LabFlow] Installing dependencies ...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto :error
)

echo [LabFlow] Starting LabFlow. The browser will open automatically when ready.
echo [LabFlow] Keep this window open while using LabFlow. Press Ctrl+C to stop.
echo.
".venv\Scripts\python.exe" run.py --open-browser
if errorlevel 1 goto :error
echo.
echo [LabFlow] Server stopped.
pause
exit /b 0

:error
echo.
echo [LabFlow] Failed to start. See the error messages above.
pause
exit /b 1
