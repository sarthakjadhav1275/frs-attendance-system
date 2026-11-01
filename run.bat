@echo off
title Face Recognition System (FRS Studio)
cd /d "%~dp0"

echo ============================================================
echo    Face Recognition Attendance & Entry System (FRS Studio)
echo ============================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] Python virtual environment not found in .venv!
    echo Please make sure .venv exists before running.
    echo.
    pause
    exit /b 1
)

echo [1/3] Starting FastAPI Backend on http://127.0.0.1:8000 ...
start "FRS-Backend" /min cmd /c "call .\.venv\Scripts\activate.bat && python -m uvicorn frs.service.api:app --host 127.0.0.1 --port 8000"

echo [2/3] Starting Vite Web Studio on http://localhost:5173 ...
start "FRS-Frontend" /min cmd /c "npm run dev -- --port 5173 --host 127.0.0.1"

echo [3/3] Waiting for services to initialize...
timeout /t 3 /nobreak >nul

echo.
echo ============================================================
echo    FRS Studio is ONLINE!
echo    - Web Application : http://localhost:5173
echo    - Backend API     : http://127.0.0.1:8000
echo    - Swagger Docs    : http://127.0.0.1:8000/docs
echo    - Master Password : Set via first-run setup (or your configured password)
echo ============================================================
echo.
echo Launching Web Application in your default browser...
start http://localhost:5173

echo.
echo Keep this window open while using FRS.
echo Press ANY KEY to stop all FRS services and exit...
pause >nul

echo.
echo Shutting down FRS services...
call "%~dp0stop.bat"
echo Done.

