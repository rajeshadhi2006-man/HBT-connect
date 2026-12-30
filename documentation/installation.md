# HTB Connect — Installation & Setup Guide

## Windows Host Commands (Run in Windows PowerShell)

1. Navigate to `HTB-Connect`:
   ```powershell
   cd "d:\ALL PROJECT\VM CON\HTB-Connect"
   ```
2. Run the Windows setup script:
   ```powershell
   .\scripts\setup-windows.ps1
   ```
3. Start the application in development mode (launches FastAPI backend + Electron desktop app):
   ```powershell
   .\scripts\start-development.ps1
   ```
4. Run the full test suite (Windows PowerShell):
   ```powershell
   .\backend\.venv\Scripts\python.exe -m pytest tests -v
   ```
5. Build the standalone Windows installer (`htb-connect-backend.exe` via PyInstaller + Electron NSIS installer):
   ```powershell
   .\scripts\build-windows.ps1
   ```

## Kali Linux VM Commands (Run inside Kali Linux)

> Never run Kali commands on Windows, and never overwrite existing `.ovpn` or SSH configs.

1. Copy `scripts/setup-kali.sh` into your Kali VM (Phase 2 SSH automation will handle agent deployment).
2. Make executable and run inside Kali:
   ```bash
   chmod +x setup-kali.sh
   ./setup-kali.sh
   ```
