@echo off
setlocal enabledelayedexpansion

REM =========================================================================
REM SMARTFLOW ODISHA — Reliable Live Launcher
REM =========================================================================

echo [SMARTFLOW] Starting pre-flight diagnostic checks...

REM Always resolve root directory using absolute path
cd /d "%~dp0"
set "SMARTFLOW_ROOT=%~dp0"
if "%SMARTFLOW_ROOT:~-1%"=="\" set "SMARTFLOW_ROOT=%SMARTFLOW_ROOT:~0,-1%"

echo [SMARTFLOW] Project root resolved to: %SMARTFLOW_ROOT%

REM 1. Check Python
where python >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Python not found on PATH. Please install Python 3.11+.
    pause
    exit /b 1
)

REM 2. Check SUMO Installation & Configuration
if not defined SUMO_HOME (
    set "SUMO_HOME=C:\Program Files (x86)\SUMO"
)
if not exist "%SUMO_HOME%\bin\sumo.exe" (
    echo [WARNING] SUMO executable not found at %SUMO_HOME%\bin\sumo.exe
    echo [WARNING] Starting in simulated engine mode fallback.
) else (
    echo [OK] Eclipse SUMO verified at %SUMO_HOME%
)

set "SUMO_CONFIG_PATH=%SMARTFLOW_ROOT%\simulation\sumo\config\smartflow.sumocfg"
if exist "%SUMO_CONFIG_PATH%" (
    echo [OK] SUMO configuration verified at: %SUMO_CONFIG_PATH%
) else (
    echo [WARNING] Expected SUMO configuration not found at: %SUMO_CONFIG_PATH%
)

REM 3. Check / Setup Python Virtual Environment
if not exist "%SMARTFLOW_ROOT%\backend\.venv\Scripts\python.exe" (
    echo [SMARTFLOW] Creating virtual environment...
    cd /d "%SMARTFLOW_ROOT%\backend"
    python -m venv .venv
    call .venv\Scripts\python -m pip install --upgrade pip
    call .venv\Scripts\pip install -r requirements.txt
    cd /d "%SMARTFLOW_ROOT%"
)

REM 4. Check / Setup Frontend Dependencies
if not exist "%SMARTFLOW_ROOT%\frontend\node_modules" (
    echo [SMARTFLOW] Installing frontend node_modules...
    cd /d "%SMARTFLOW_ROOT%\frontend"
    call npm install
    cd /d "%SMARTFLOW_ROOT%"
)

REM 5. Ensure safe backend .env exists
if not exist "%SMARTFLOW_ROOT%\backend\.env" (
    echo [SMARTFLOW] Generating local backend\.env...
    copy "%SMARTFLOW_ROOT%\backend\.env.example" "%SMARTFLOW_ROOT%\backend\.env" >nul
)

REM 6. Kill any previous stuck backend or SUMO processes
taskkill /F /IM sumo.exe >nul 2>&1
taskkill /F /IM sumo-gui.exe >nul 2>&1

echo [SMARTFLOW] Starting FastAPI backend on http://127.0.0.1:8000 ...
start "SMARTFLOW Backend" cmd /k "cd /d %SMARTFLOW_ROOT%\backend && .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000"

REM 7. Wait until backend health check responds 200 OK
echo [SMARTFLOW] Waiting for backend to become healthy...
set /a attempts=0
:WAIT_LOOP
timeout /t 2 /nobreak >nul
set /a attempts+=1

powershell -Command "try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8000/health' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>&1
if %ERRORLEVEL% equ 0 (
    echo [OK] Backend is healthy and listening on http://127.0.0.1:8000
    goto START_FRONTEND
)

if %attempts% geq 15 (
    echo [ERROR] Backend failed to start within 30 seconds.
    echo Check the 'SMARTFLOW Backend' terminal window for Python tracebacks.
    pause
    exit /b 1
)
goto WAIT_LOOP

:START_FRONTEND
echo [SMARTFLOW] Starting Vite frontend on http://localhost:5173 ...
start "SMARTFLOW Frontend" cmd /k "cd /d %SMARTFLOW_ROOT%\frontend && npm run dev"

timeout /t 3 /nobreak >nul

echo [SMARTFLOW] Opening application in default browser...
start http://localhost:5173

echo =========================================================================
echo SMARTFLOW ODISHA is running!
echo -------------------------------------------------------------------------
echo Frontend: http://localhost:5173
echo Backend:  http://127.0.0.1:8000/docs
echo Login:    admin@smartflow.local / ChangeMe123!
echo =========================================================================
