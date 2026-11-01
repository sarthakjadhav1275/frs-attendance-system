# Face Recognition System (FRS Studio) - PowerShell Startup Script
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "   Face Recognition Attendance & Entry System (FRS Studio)   " -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

$pythonExe = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $pythonExe)) {
    Write-Host "[ERROR] Virtual environment not found in .venv" -ForegroundColor Red
    exit 1
}

Write-Host "[1/3] Starting FastAPI Backend on http://127.0.0.1:8000..." -ForegroundColor Yellow
$backendJob = Start-Process -FilePath $pythonExe -ArgumentList "-m uvicorn frs.service.api:app --host 127.0.0.1 --port 8000" -PassThru -WindowStyle Minimized

Write-Host "[2/3] Starting Vite Web Studio on http://localhost:5173..." -ForegroundColor Yellow
$frontendJob = Start-Process -FilePath "cmd.exe" -ArgumentList "/c npm run dev -- --port 5173 --host 127.0.0.1" -PassThru -WindowStyle Minimized

Write-Host "[3/3] Waiting for services to initialize..." -ForegroundColor Yellow
Start-Sleep -Seconds 3

Write-Host ""
Write-Host "============================================================" -ForegroundColor Green
Write-Host "   FRS Studio is ONLINE!" -ForegroundColor Green
Write-Host "   - Web Application : http://localhost:5173" -ForegroundColor White
Write-Host "   - Backend API     : http://127.0.0.1:8000" -ForegroundColor White
Write-Host "   - Master Password : Set via first-run setup (or your configured password)" -ForegroundColor White
Write-Host "============================================================" -ForegroundColor Green
Write-Host ""

Start-Process "http://localhost:5173"

Write-Host "Press [Enter] to stop all FRS services..." -ForegroundColor Magenta
Read-Host

Write-Host "Stopping FRS services..." -ForegroundColor Yellow
try {
    if ($backendJob -and -not $backendJob.HasExited) { Stop-Process -Id $backendJob.Id -Force -ErrorAction SilentlyContinue }
    if ($frontendJob -and -not $frontendJob.HasExited) { Stop-Process -Id $frontendJob.Id -Force -ErrorAction SilentlyContinue }
    & (Join-Path $PSScriptRoot "stop.bat")
} catch {}
Write-Host "All FRS services stopped cleanly." -ForegroundColor Green

