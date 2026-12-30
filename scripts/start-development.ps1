# HTB Connect — Development Launcher (Windows PowerShell)
# Starts FastAPI backend on 127.0.0.1:8765 and Electron + React frontend.

$ErrorActionPreference = "Stop"
Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $ProjectRoot "backend"
$DesktopDir = Join-Path $ProjectRoot "desktop"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    throw "Backend virtualenv missing. Run .\scripts\setup-windows.ps1 first."
}

Write-Host "Starting FastAPI backend on http://127.0.0.1:8765 ..." -ForegroundColor Cyan
$backendProc = Start-Process -FilePath $VenvPython `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8765", "--reload" `
    -WorkingDirectory $BackendDir `
    -PassThru

try {
    Write-Host "Starting Electron + React desktop application..." -ForegroundColor Cyan
    Push-Location $DesktopDir
    try {
        npm run dev
    } finally {
        Pop-Location
    }
} finally {
    if ($backendProc -and -not $backendProc.HasExited) {
        Write-Host "Stopping FastAPI backend..." -ForegroundColor Yellow
        Stop-Process -Id $backendProc.Id -Force
    }
}
