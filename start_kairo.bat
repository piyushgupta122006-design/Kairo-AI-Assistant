@echo off
setlocal EnableDelayedExpansion
title KAIRO // Tactical AI Desktop Assistant — Launcher

:: ─────────────────────────────────────────────────────
:: 0. Anchor working directory to script location
::    Guarantees correct paths via terminal or Explorer double-click
:: ─────────────────────────────────────────────────────
cd /d "%~dp0"

echo.
echo  ======================================================
echo    KAIRO Desktop AI Assistant — Launch Sequence Init
echo  ======================================================
echo.

:: ─────────────────────────────────────────────────────
:: 1. Pre-flight: Python Check
:: ─────────────────────────────────────────────────────
where python >nul 2>nul
if errorlevel 1 (
    echo  [ERROR] Python is not installed or not in PATH.
    echo         Install Python and ensure it is added to PATH.
    pause
    exit /b 1
)
echo  [OK] Python detected.

:: ─────────────────────────────────────────────────────
:: 2. Pre-flight: Node / NPM Check
:: ─────────────────────────────────────────────────────
where npm >nul 2>nul
if errorlevel 1 (
    echo  [ERROR] Node/NPM is not installed or not in PATH.
    echo         Install Node.js from https://nodejs.org/
    pause
    exit /b 1
)
echo  [OK] Node/NPM detected.
echo.

:: ─────────────────────────────────────────────────────
:: 3. Port Conflict Resolution — Port 8000 (FastAPI Backend)
:: ─────────────────────────────────────────────────────
for /f "tokens=5" %%P in ('netstat -ano ^| findstr /R /C:":8000 " ^| findstr /I "LISTENING" 2^>nul') do (
    set "PID_8000=%%P"
    goto :check8000
)
:check8000
if defined PID_8000 (
    echo  [WARN] Port 8000 is in use by PID !PID_8000!.
    set /p "CHOICE_8000=Kill process to proceed? (Y/N): "
    if /i "!CHOICE_8000!"=="Y" (
        taskkill /F /T /PID !PID_8000! >nul 2>nul
        timeout /t 1 /nobreak >nul
        echo  [OK] Terminated PID !PID_8000! and released port 8000.
    ) else (
        echo  [ABORT] Cannot start backend — port 8000 is occupied.
        pause
        exit /b 1
    )
    set "PID_8000="
)

:: ─────────────────────────────────────────────────────
:: 4. Port Conflict Resolution — Port 5173 (Vite HUD Frontend)
:: ─────────────────────────────────────────────────────
for /f "tokens=5" %%P in ('netstat -ano ^| findstr /R /C:":5173 " ^| findstr /I "LISTENING" 2^>nul') do (
    set "PID_5173=%%P"
    goto :check5173
)
:check5173
if defined PID_5173 (
    echo  [WARN] Port 5173 is in use by PID !PID_5173!.
    set /p "CHOICE_5173=Kill process to proceed? (Y/N): "
    if /i "!CHOICE_5173!"=="Y" (
        taskkill /F /T /PID !PID_5173! >nul 2>nul
        timeout /t 1 /nobreak >nul
        echo  [OK] Terminated PID !PID_5173! and released port 5173.
    ) else (
        echo  [ABORT] Cannot start frontend — port 5173 is occupied.
        pause
        exit /b 1
    )
    set "PID_5173="
)

:: ─────────────────────────────────────────────────────
:: 5. Launch FastAPI Backend
:: ─────────────────────────────────────────────────────
echo.
echo  [LAUNCH] Starting FastAPI backend on port 8000...
start "Kairo Backend (FastAPI)" cmd /k "cd server && python main.py"

:: Wait 3 seconds for backend initialization
timeout /t 3 /nobreak >nul

:: ─────────────────────────────────────────────────────
:: 6. Launch Vite Frontend HUD
:: ─────────────────────────────────────────────────────
echo  [LAUNCH] Starting Vite HUD on port 5173...
start "Kairo Frontend (Vite HUD)" cmd /k "cd client && npm run dev"

:: Wait 2 seconds for Vite dev server initialization
timeout /t 2 /nobreak >nul

:: ─────────────────────────────────────────────────────
:: 7. Auto-launch Browser
:: ─────────────────────────────────────────────────────
echo  [BROWSER] Launching HUD in browser: http://localhost:5173 ...
start http://localhost:5173

echo.
echo  ======================================================
echo    KAIRO is online! Both services running concurrently.
echo    Backend : http://localhost:8000/health
echo    Frontend: http://localhost:5173
echo  ======================================================
echo.

endlocal

