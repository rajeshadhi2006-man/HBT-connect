# HTB Connect — Windows Development Setup Script
# Run inside Windows PowerShell from HTB-Connect/scripts or repo root.

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot

Write-Host "=== HTB Connect Windows Setup ===" -ForegroundColor Cyan

# 1. Verify Python
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) {
    throw "Python 3.11+ was not found on PATH. Install Python from python.org and retry."
}
Write-Host "[OK] Python: $($py.Source)" -ForegroundColor Green

# 2. Verify Node.js / npm
$npm = Get-Command npm -ErrorAction SilentlyContinue
if (-not $npm) {
    throw "Node.js / npm was not found on PATH. Install Node.js LTS and retry."
}
Write-Host "[OK] npm: $($npm.Source)" -ForegroundColor Green

# 3. Detect VirtualBox dynamically (never hardcode a single path)
$vboxFound = $false
if (Get-Command VBoxManage -ErrorAction SilentlyContinue) {
    $vboxFound = $true
} elseif ($env:VBOX_MSI_INSTALL_PATH -and (Test-Path (Join-Path $env:VBOX_MSI_INSTALL_PATH "VBoxManage.exe"))) {
    $vboxFound = $true
} else {
    $reg = Get-ItemProperty "HKLM:\SOFTWARE\Oracle\VirtualBox" -ErrorAction SilentlyContinue
    if ($reg -and (Test-Path (Join-Path $reg.InstallDir "VBoxManage.exe"))) {
        $vboxFound = $true
    }
}
if ($vboxFound) {
    Write-Host "[OK] VirtualBox detected." -ForegroundColor Green
} else {
    Write-Warning "VirtualBox was not detected. VM management requires Oracle VirtualBox."
}

# 4. Backend virtual environment
$BackendDir = Join-Path $ProjectRoot "backend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "Creating Python virtual environment..." -ForegroundColor Yellow
    python -m venv (Join-Path $BackendDir ".venv")
}
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r (Join-Path $BackendDir "requirements.txt")

# 5. Desktop npm dependencies
$DesktopDir = Join-Path $ProjectRoot "desktop"
Push-Location $DesktopDir
try {
    npm install
} finally {
    Pop-Location
}

Write-Host "`nSetup complete! Run .\scripts\start-development.ps1 to launch HTB Connect." -ForegroundColor Cyan
