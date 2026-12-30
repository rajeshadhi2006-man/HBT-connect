# HTB Connect — Advanced Cybersecurity Lab Manager

Unified Windows + VirtualBox + Kali Linux + Hack The Box desktop control center.

## Implemented Capabilities (Phases 1–6 Complete)

- **Windows Desktop Controller (`desktop/`)**: Electron + React + TypeScript + Tailwind CSS + Lucide React + `xterm.js` SOC dashboard with strict `contextIsolation` and IPC token authentication.
- **FastAPI Backend (`backend/`)**: Authenticated REST & WebSocket APIs bound to `127.0.0.1:8765`, SQLite + SQLAlchemy + Alembic (15 tables), `psutil` host telemetry, Fernet secret vaults, and audit logging.
- **VirtualBox Manager**: Dynamic `VBoxManage` detection (no hardcoded paths/UUIDs), Kali VM selection, GUI/headless start, confirmed graceful shutdown/restart, and adapter/guest IP inspection.
- **Kali Linux Agent (`kali-agent/`)**: SFTP-deployed stdlib Python agent over TOFU-pinned Ed25519 SSH (`status`, `network-monitor`, `vpn-*`, `recon`).
- **OpenVPN & Network Monitor**: Encrypted `.ovpn` vault, OpenVPN daemon lifecycle inside Kali, `tun0` & lost-connection detection, redacted logs, `ip addr`/`ip route`/`nmcli`/`ss`/DNS/ping/port diagnostics.
- **Remote Terminal, Targets & Recon**: Multi-tab SSH PTY `xterm.js` terminal, HTB target & session tracking, and authorized `nmap`/`smbclient` reconnaissance with preview & confirmation.
- **CTF Workspace, Flags & Daily Progress**: Sectioned Markdown notes, Fernet-encrypted masked flags, write-up template generator & `.md` export, streak & difficulty tracker.

## Quick Start

- **Windows Setup & Dev**:
  ```powershell
  cd HTB-Connect
  .\scripts\setup-windows.ps1
  .\scripts\start-development.ps1
  ```
- **Windows Production Installer Build**:
  ```powershell
  .\scripts\build-windows.ps1
  ```
- **Kali Linux VM Setup** (run inside Kali):
  ```bash
  chmod +x setup-kali.sh
  ./setup-kali.sh
  ```

See [documentation/installation.md](documentation/installation.md), [documentation/architecture.md](documentation/architecture.md), [documentation/api.md](documentation/api.md), and [documentation/security.md](documentation/security.md).
