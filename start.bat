@echo off
rem Starts Phonara and opens it in your browser. Close this window (or press Ctrl+C) to stop it.
setlocal
cd /d "%~dp0"
title Phonara

if not exist ".venv\Scripts\python.exe" (
    echo Phonara is not installed yet. Run this once:
    echo.
    echo     powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
    echo.
    pause
    exit /b 1
)

netstat -ano | findstr ":8000 " | findstr LISTENING >nul
if not errorlevel 1 (
    echo Port 8000 is already in use. Phonara may already be running in another window.
    echo Open http://127.0.0.1:8000 or close the other window, then try again.
    echo.
    pause
    exit /b 1
)

if not exist "frontend\dist\index.html" (
    echo Note: the web interface is not built, so only the API will be available.
    echo Run scripts\setup.ps1 to build it.
    echo.
)

echo Starting Phonara. The first start takes a little while while the model loads.
start "" /min cmd /c "ping -n 9 127.0.0.1 >nul & start http://127.0.0.1:8000"
".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

echo.
echo Phonara stopped.
pause
