# Convenience launcher for FORENSIQ (starts FastAPI backend and Vite frontend in separate windows)
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root\backend'; .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root\frontend'; npm.cmd run dev"

Write-Host "FORENSIQ Backend:  http://127.0.0.1:8000/docs" -ForegroundColor Cyan
Write-Host "FORENSIQ Frontend: http://localhost:5173" -ForegroundColor Green
