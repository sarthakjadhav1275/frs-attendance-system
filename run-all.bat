@echo off
title Face Recognition System (App + API + Website)
cd /d "%~dp0"

echo ============================================================
echo    Face Recognition Attendance ^& Entry System
echo    Dashboard 5173  +  API 8000  +  Website 5500
echo ============================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Python virtual environment not found in .venv!
    echo Please make sure .venv exists before running.
    echo.
    pause
    exit /b 1
)

echo [1/3] Starting FastAPI backend on http://127.0.0.1:8000 ...
start "FRS-Backend" /min cmd /c "call .\.venv\Scripts\activate.bat && python -m uvicorn frs.service.api:app --host 127.0.0.1 --port 8000"

echo [2/3] Starting Vite dashboard on http://127.0.0.1:5173 ...
start "FRS-Frontend" /min cmd /c "npm run dev -- --port 5173 --host 127.0.0.1"

echo [3/3] Starting marketing site on http://127.0.0.1:5500 ...
start "FRS-Site" /min cmd /c ".\.venv\Scripts\python.exe -m http.server 5500 --directory site --bind 127.0.0.1"

echo.
echo Waiting for the services to initialise...
ping -n 5 127.0.0.1 >nul

echo.
echo ============================================================
echo    FRS is ONLINE
echo    - Dashboard : http://127.0.0.1:5173
echo    - API       : http://127.0.0.1:8000
echo    - API docs  : http://127.0.0.1:8000/docs
echo    - Website   : http://127.0.0.1:5500
echo ============================================================
echo.
echo Opening the dashboard in your browser...
start "" http://127.0.0.1:5173

echo.
if defined FRS_NO_WAIT (
    rem Start-only mode: leave the services running and exit immediately.
    rem Useful for shortcuts, Task Scheduler or automation. Stop with stop.bat.
    echo Services are running. Run stop.bat to shut them down.
    exit /b 0
)

echo Keep this window open while using FRS.
echo Press ANY KEY to stop all three services and exit...
pause >nul

echo.
echo Shutting down FRS services...
call "%~dp0stop.bat"
echo Done.
