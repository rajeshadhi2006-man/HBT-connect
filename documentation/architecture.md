# HTB Connect — Architecture Overview

## Components

1. **Windows Desktop Controller (`desktop/`)**
   - Built with Electron, React, TypeScript, Tailwind CSS, Lucide React, and xterm.js.
   - Enforces `contextIsolation: true`, `nodeIntegration: false`, and `sandbox: true`.
   - Communicates exclusively with the local FastAPI backend over `http://127.0.0.1:8765` and `ws://127.0.0.1:8765/ws/status`.

2. **FastAPI Backend Service (`backend/`)**
   - Bound to `127.0.0.1:8765` by default.
   - Manages SQLite persistence via SQLAlchemy + Alembic (`database/htb_connect.db`).
   - Detects VirtualBox dynamically (`PATH`, `VBOX_MSI_INSTALL_PATH`, Windows Registry) and queries real VM inventory with `VBoxManage` (`shell=False`).
   - Collects real Windows host metrics via `psutil` and streams live dashboard updates over WebSockets.

3. **Kali Linux Agent (`kali-agent/` — Phase 2+)**
   - Python agent deployed inside the user's selected Kali VM.
   - Communicates over authenticated SSH; manages OpenVPN (`tun0`), interface diagnostics, remote PTY sessions, and authorized reconnaissance execution.
