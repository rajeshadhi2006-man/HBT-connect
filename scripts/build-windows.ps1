# HTB Connect — Windows Production Build Script (PyInstaller + Electron Builder)
# Run in Windows PowerShell from HTB-Connect or HTB-Connect/scripts.

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $ProjectRoot "backend"
$DesktopDir = Join-Path $ProjectRoot "desktop"
$DesktopDistDir = Join-Path $DesktopDir "dist"
$KaliAgentDir = Join-Path $ProjectRoot "kali-agent\agent"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    throw "Backend virtualenv missing. Run .\scripts\setup-windows.ps1 first."
}

Write-Host "=== 1. Building React + Electron frontend assets ===" -ForegroundColor Cyan
Push-Location $DesktopDir
try {
    npm run build
} finally {
    Pop-Location
}

Write-Host "=== 2. Ensuring PyInstaller is installed ===" -ForegroundColor Cyan
& $VenvPython -m pip install "pyinstaller>=6.11.0"

Write-Host "=== 3. Building standalone FastAPI backend executable ===" -ForegroundColor Cyan
Push-Location $BackendDir
try {
    & $VenvPython -m PyInstaller `
        --noconfirm `
        --onefile `
        --name "htb-connect-backend" `
        --add-data "$KaliAgentDir;kali_agent/agent" `
        --add-data "$DesktopDistDir;desktop_dist" `
        --hidden-import "uvicorn.logging" `
        --hidden-import "uvicorn.loops.auto" `
        --hidden-import "uvicorn.protocols.http.auto" `
        --hidden-import "uvicorn.protocols.websockets.auto" `
        --hidden-import "uvicorn.lifespan.on" `
        run_backend.py
} finally {
    Pop-Location
}

Write-Host "=== 4. Packaging Electron Windows installer & portable exe ===" -ForegroundColor Cyan
Push-Location $DesktopDir
try {
    npm install --save-dev electron-builder
    npm run dist:win
} finally {
    Pop-Location
}

Write-Host "`nBuild artifacts generated in HTB-Connect\desktop\release\" -ForegroundColor Green
