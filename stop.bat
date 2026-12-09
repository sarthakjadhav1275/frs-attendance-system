@echo off
title Stop FRS Services
cd /d "%~dp0"

echo Stopping FRS backend, dashboard and website services...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'uvicorn frs\.service\.api' -or $_.CommandLine -match 'vite' -or $_.CommandLine -match 'http\.server 5500' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"

for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8000.*LISTENING"') do (
    taskkill /F /PID %%a >nul 2>&1
)
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":5173.*LISTENING"') do (
    taskkill /F /PID %%a >nul 2>&1
)
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":5500.*LISTENING"') do (
    taskkill /F /PID %%a >nul 2>&1
)

echo [OK] All FRS services stopped cleanly.
ping -n 3 127.0.0.1 >nul
