#!/usr/bin/env bash
# Face Recognition Attendance & Entry System (FRS) - Startup Script
set -e

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
cd "$DIR"

echo "============================================================"
echo "   Face Recognition Attendance & Entry System (FRS Studio)   "
echo "============================================================"

# Check venv
if [ -f ".venv/Scripts/python.exe" ]; then
    PY_BIN=".venv/Scripts/python.exe"
elif [ -f ".venv/bin/python" ]; then
    PY_BIN=".venv/bin/python"
else
    echo "[ERROR] Virtual environment not found in .venv"
    exit 1
fi

echo "[1/3] Starting FastAPI Backend on port 8000..."
$PY_BIN -m uvicorn frs.service.api:app --host 127.0.0.1 --port 8000 &
BACKEND_PID=$!

echo "[2/3] Starting Vite Frontend on port 5173..."
npm run dev -- --port 5173 --host 127.0.0.1 &
FRONTEND_PID=$!

cleanup() {
    echo ""
    echo "Shutting down FRS services..."
    kill $BACKEND_PID 2>/dev/null || true
    kill $FRONTEND_PID 2>/dev/null || true
    exit 0
}

trap cleanup SIGINT SIGTERM EXIT

sleep 3
echo ""
echo "============================================================"
echo "   FRS Studio is ONLINE!"
echo "   - Web Application : http://localhost:5173"
echo "   - Backend API     : http://127.0.0.1:8000"
echo "   - Master Password : admin"
echo "============================================================"
echo ""

# Try opening default browser
if command -v start >/dev/null 2>&1; then
    start http://localhost:5173 2>/dev/null || true
elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open http://localhost:5173 2>/dev/null || true
fi

echo "Press Ctrl+C to stop all FRS services..."
wait

