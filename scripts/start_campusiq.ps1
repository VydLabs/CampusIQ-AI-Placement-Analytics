<#
.SYNOPSIS
Launch CampusIQ FastAPI backend and Streamlit frontend on Windows PowerShell.

.EXAMPLE
.\scripts\start_campusiq.ps1
.\scripts\start_campusiq.ps1 -Network
.\scripts\start_campusiq.ps1 -DemoMode -Network
#>
param(
    [int]$ApiPort = 8000,
    [int]$UiPort = 8501,
    [switch]$Network,
    [switch]$DemoMode
)

$ErrorActionPreference = "Stop"
$CampusIqRoot = Split-Path -Parent $PSScriptRoot
$PythonExe = Join-Path $CampusIqRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $PythonExe)) {
    throw "Virtual environment not found at $PythonExe. Create it with: python -m venv .venv"
}

$UiAddress = if ($Network) { "0.0.0.0" } else { "127.0.0.1" }
$env:API_BASE_URL = "http://127.0.0.1:$ApiPort"

if ($DemoMode) {
    $DemoDb = (Join-Path $CampusIqRoot "data\processed\campusiq_demo.db") -replace "\\", "/"
    $env:DATABASE_URL = "sqlite:///$DemoDb"
    if (-not $env:JWT_SECRET_KEY) {
        $env:JWT_SECRET_KEY = "campusiq-local-demo-ephemeral-key"
    }
    Write-Host "[CampusIQ] Starting in isolated SQLite DemoMode ($DemoDb)..." -ForegroundColor Yellow
    & $PythonExe -c "from sqlalchemy import create_engine; import os; from database.models import Base; from database.session import SessionLocal; from backend.auth.bootstrap import ensure_roles; from database.seed_demo import seed_demo_data; e=create_engine(os.environ['DATABASE_URL']); Base.metadata.create_all(bind=e); e.dispose(); seed_demo_data()"
}

Write-Host "[CampusIQ] Launching FastAPI backend on http://127.0.0.1:$ApiPort ..." -ForegroundColor Cyan
$ApiProc = Start-Process -FilePath $PythonExe -ArgumentList "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "$ApiPort" -WorkingDirectory $CampusIqRoot -PassThru

Write-Host "[CampusIQ] Launching Streamlit UI on http://${UiAddress}:$UiPort ..." -ForegroundColor Green
try {
    Set-Location $CampusIqRoot
    & $PythonExe -m streamlit run frontend/app.py --server.address $UiAddress --server.port $UiPort
}
finally {
    if ($ApiProc -and -not $ApiProc.HasExited) {
        Stop-Process -Id $ApiProc.Id -Force -ErrorAction SilentlyContinue
    }
}
