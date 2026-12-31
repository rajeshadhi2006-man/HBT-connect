# HTB Connect — Install 24/7 Independent Windows Background Service & Desktop Shortcut
# Runs completely outside Antigravity: auto-starts backend at Windows logon and puts "HTB Connect" on your Desktop.

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$BackendExeSrc = Join-Path $ProjectRoot "backend\dist\htb-connect-backend.exe"
$UnpackedAppSrc = Join-Path $ProjectRoot "desktop\release\win-unpacked"

if (-not (Test-Path $BackendExeSrc)) {
    throw "Backend executable missing ($BackendExeSrc). Run .\scripts\build-windows.ps1 first."
}
if (-not (Test-Path (Join-Path $UnpackedAppSrc "HTB Connect.exe"))) {
    throw "Packaged Electron app missing ($UnpackedAppSrc). Run .\scripts\build-windows.ps1 first."
}

$InstallRoot = Join-Path $env:LOCALAPPDATA "HTB-Connect"
$BackendInstallDir = Join-Path $InstallRoot "service"
$DesktopAppInstallDir = Join-Path $InstallRoot "app"

New-Item -ItemType Directory -Path $BackendInstallDir -Force | Out-Null
New-Item -ItemType Directory -Path $DesktopAppInstallDir -Force | Out-Null

# Stop any running instance before updating installed binaries
Get-Process "HTB Connect", "htb-connect-backend" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 600

Copy-Item $BackendExeSrc (Join-Path $BackendInstallDir "htb-connect-backend.exe") -Force
Copy-Item "$UnpackedAppSrc\*" $DesktopAppInstallDir -Recurse -Force

# Write a clean hidden launcher script for Task Scheduler (runs without console window)
$LauncherVbs = Join-Path $BackendInstallDir "launch-backend-hidden.vbs"
$BackendInstalledExe = Join-Path $BackendInstallDir "htb-connect-backend.exe"
$vbsContent = "Set shell = CreateObject(`"WScript.Shell`")`r`nshell.Run `"`"`"$BackendInstalledExe`"`"`", 0, False"
Set-Content -Path $LauncherVbs -Value $vbsContent -Encoding ASCII

# Register Windows Scheduled Task for current user (auto-starts 24/7 at logon, independent of Antigravity)
$TaskName = "HTBConnectBackend24x7"
$Action = New-ScheduledTaskAction -Execute "wscript.exe" -Argument "`"$LauncherVbs`""
$Trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null
Start-ScheduledTask -TaskName $TaskName

# Create Desktop shortcut: "HTB Connect.lnk"
$DesktopDir = [Environment]::GetFolderPath("Desktop")
$ShortcutPath = Join-Path $DesktopDir "HTB Connect.lnk"
$InstalledDesktopExe = Join-Path $DesktopAppInstallDir "HTB Connect.exe"

$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath = $InstalledDesktopExe
$Shortcut.WorkingDirectory = $DesktopAppInstallDir
$Shortcut.Description = "HTB Connect — Cybersecurity Lab Manager"
$Shortcut.Save()

Write-Host "[OK] Installed 24/7 Scheduled Task: $TaskName" -ForegroundColor Green
Write-Host "[OK] Created Desktop Shortcut: $ShortcutPath" -ForegroundColor Green
Write-Host "[OK] Web UI also available at: http://127.0.0.1:8765/" -ForegroundColor Cyan
