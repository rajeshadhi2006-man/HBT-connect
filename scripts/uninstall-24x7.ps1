# HTB Connect — Remove 24/7 Windows Background Service & Desktop Shortcut

$ErrorActionPreference = "Stop"
$TaskName = "HTBConnectBackend24x7"

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "[OK] Removed Scheduled Task: $TaskName" -ForegroundColor Green
}

Get-Process "HTB Connect", "htb-connect-backend" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue

$DesktopShortcut = Join-Path ([Environment]::GetFolderPath("Desktop")) "HTB Connect.lnk"
if (Test-Path $DesktopShortcut) {
    Remove-Item $DesktopShortcut -Force
    Write-Host "[OK] Removed Desktop Shortcut: $DesktopShortcut" -ForegroundColor Green
}
