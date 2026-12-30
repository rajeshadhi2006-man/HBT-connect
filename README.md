# HTB Connect — Advanced Cybersecurity Lab Manager

[![Desktop](https://img.shields.io/badge/Desktop-Electron%20%2B%20React%20%2B%20TypeScript-00E5FF?style=flat-square)](desktop/package.json)
[![Backend](https://img.shields.io/badge/Backend-FastAPI%20%2B%20SQLAlchemy%20%2B%20WebSockets-00FF88?style=flat-square)](backend/requirements.txt)
[![Database](https://img.shields.io/badge/Database-SQLite%20%2B%20Alembic-111827?style=flat-square)](database/migrations)
[![Platform](https://img.shields.io/badge/Platform-Windows%2011%20%2B%20VirtualBox%20%2B%20Kali%20Linux-0B1220?style=flat-square)](documentation/architecture.md)

**HTB Connect** is a production-oriented, locally orchestrated cybersecurity lab control center that unifies a **Windows host**, **Oracle VirtualBox**, a **Kali Linux guest VM**, and **Hack The Box (HTB)** workflows inside a single SOC-inspired desktop application.

All system telemetry, VM states, OpenVPN tunnel checks, interactive SSH terminals, authorized reconnaissance runs, encrypted flag storage, and learning analytics are driven by real OS, hypervisor, and database state—no simulated outputs or hardcoded machine UUIDs/target IPs.

---

## System Architecture

```mermaid
flowchart LR
    subgraph WIN["Windows Host"]
        UI["Electron + React + TypeScript<br/>(xterm.js, Tailwind CSS)"]
        API["FastAPI Backend (127.0.0.1:8765)<br/>X-HTB-Token + WS ?token="]
        DB[("SQLite + Alembic<br/>15 Tables + Audit Trail")]
        VAULT["Fernet Vaults<br/>.keys/ & .vpn_profiles/"]
        VBOX["VirtualBox VBoxManage CLI<br/>(Dynamic Path & UUID Detection)"]
        UI <-->|"IPC Token + REST / WebSockets"| API
        API <--> DB
        API <--> VAULT
        API -->|"shell=False"| VBOX
    end

    subgraph KALI["Kali Linux Guest VM (VirtualBox)"]
        SSH["OpenSSH Server<br/>Ed25519 + TOFU Fingerprint Pinning"]
        AGENT["Kali Python Agent<br/>(~/.htb-connect-agent)"]
        OVPN["OpenVPN Daemon (tun0)"]
        TOOLS["ip / nmcli / ss / ping / traceroute / nmap / smbclient"]
        AGENT --> OVPN
        AGENT --> TOOLS
    end

    API <-->|"Paramiko SSH / SFTP / PTY"| SSH
    SSH <--> AGENT
    OVPN <-->|"Official HTB .ovpn"| HTB["Hack The Box Lab Network"]
```

### Three-Tier Design

1. **Windows Desktop Controller (`desktop/`)**
   - Built with **Electron 33**, **React 18**, **TypeScript**, **Tailwind CSS**, **Lucide React**, and **xterm.js** (`@xterm/xterm` + `@xterm/addon-fit`).
   - Enforces `nodeIntegration: false`, `contextIsolation: true`, `sandbox: true`, and strict Content Security Policy in [desktop/index.html](desktop/index.html).
   - Receives its local session token from the Electron main process over `contextBridge` IPC and bundles the standalone PyInstaller backend in production builds.
2. **FastAPI Backend Service (`backend/`)**
   - Bound exclusively to `127.0.0.1:8765` with constant-time `X-HTB-Token` authentication on REST endpoints and `?token=` verification on WebSockets.
   - Manages **SQLite** persistence (`WAL` mode + `PRAGMA foreign_keys=ON`), dynamic `VBoxManage` inspection/control, Fernet encryption vaults, Paramiko SSH/SFTP/PTY bridging, and `psutil` host telemetry.
3. **Kali Linux Agent (`kali-agent/`)**
   - Zero-dependency Python 3 stdlib agent deployed over SFTP to `~/.htb-connect-agent/` on the user-selected Kali VM.
   - Executed strictly over authenticated SSH (never exposes an unauthenticated network listener on Kali) for system health, `tun0`/OpenVPN management, network diagnostics, and parameterized reconnaissance.

---

## Core Modules (12-View SOC Workspace)

| Module | Key Capabilities | Implementation |
| :--- | :--- | :--- |
| **Dashboard** | Live Kali VM state, HTB VPN & `tun0` status, Kali/VPN/Target IPs, host & Kali CPU/RAM, active challenge, daily completions, and SQLite audit feed | [DashboardPage.tsx](desktop/src/pages/DashboardPage.tsx) |
| **Virtual Machine Manager** | Dynamic `VBoxManage` detection (`PATH`, `VBOX_MSI_INSTALL_PATH`, Registry), Kali VM selection, GUI/headless start, confirmed ACPI shutdown/restart, NIC/NAT inspection, Ed25519 SSH setup & SFTP agent deploy | [VmManagerPage.tsx](desktop/src/pages/VmManagerPage.tsx) |
| **VPN Manager** | Encrypted `.ovpn` import, OpenVPN daemon lifecycle inside Kali, `tun0` & lost-connection detection, auth error parsing, safe retry cooldown, and dual-redacted logs | [VpnManagerPage.tsx](desktop/src/pages/VpnManagerPage.tsx) |
| **Network Monitor** | `tun0`/`eth0`/`wlan0` details, routing table, default gateway, DNS resolution, internet reachability, `ip link`, `nmcli`, `ss`, `ping`, TCP port probes, and `traceroute` | [NetworkMonitorPage.tsx](desktop/src/pages/NetworkMonitorPage.tsx) |
| **Remote Terminal** | Multi-tab interactive `xterm.js` terminal backed by live Kali SSH PTY (`xterm-256color`), dynamic resize, copy/paste, session termination, and command history | [RemoteTerminalPage.tsx](desktop/src/pages/RemoteTerminalPage.tsx) |
| **HTB Target Manager** | Target registry with user-configurable IPs, `Dancing` (Tier 0 SMB) starter template, service notes, completion tracking, and timed challenge sessions | [TargetManagerPage.tsx](desktop/src/pages/TargetManagerPage.tsx) |
| **Reconnaissance** | Authorized Kali scans (`nmap -sn`, `-sC -sV`, `-p-`, custom ports, `smbclient -L`, HTTP/DNS NSE scripts) with target validation, command preview, confirmation gate, timeout, and history | [ReconnaissancePage.tsx](desktop/src/pages/ReconnaissancePage.tsx) |
| **CTF Workspace** | Challenge search, tag filtering, and sectioned Markdown notes (`Services`, `Enumeration`, `Findings`, `Privilege Escalation`, `Lessons Learned`) | [CtfWorkspacePage.tsx](desktop/src/pages/CtfWorkspacePage.tsx) |
| **Flags & Write-ups** | Fernet-encrypted flag storage masked by default (`confirm: true` audited reveal), structured CTF write-up template generator, Markdown editor, and `.md` export | [FlagsWriteupsPage.tsx](desktop/src/pages/FlagsWriteupsPage.tsx) |
| **Daily Progress** | Active challenge streak, total challenges, Easy/Medium/Hard distribution, learning hours, 14-day activity bar chart, and daily notes | [DailyProgressPage.tsx](desktop/src/pages/DailyProgressPage.tsx) |
| **Activity Logs** | Immutable, secret-redacted `audit_logs` timeline from SQLite | [ActivityLogsPage.tsx](desktop/src/pages/ActivityLogsPage.tsx) |
| **Settings** | Persisted SQLite `application_settings` management with change auditing | [SettingsPage.tsx](desktop/src/pages/SettingsPage.tsx) |

---

## Security Controls

- **Local API & WebSocket Isolation**: FastAPI binds to `127.0.0.1`; every `/api/v1/*` route (excluding `/api/v1/health`) requires `X-HTB-Token` (`hmac.compare_digest`), and WebSockets require `?token=`.
- **Key-Based SSH + TOFU Pinning**: Ed25519 keys are generated in `backend/.keys/` with private keys never exposed via API or UI; `TofuHostKeyPolicy` pins Kali's host key fingerprint in `devices.fingerprint`.
- **Encryption at Rest**: `.ovpn` configurations (`backend/.vpn_profiles/*.enc`) and captured CTF flags (`flags.encrypted_value`) use Fernet (`cryptography`).
- **Command & Config Validation**:
  - `VBoxManage` and Kali agent subprocesses run strictly with `shell=False` argument lists and bounded timeouts.
  - `.ovpn` importer rejects dangerous script-hook directives (`up`, `down`, `route-up`, `tls-verify`, etc.).
  - Reconnaissance scans require a registered target in `htb_targets`, private/HTB lab IP range validation (blocking arbitrary public IPs), command preview, and explicit confirmation.
- **Secret Redaction**: `redact_sensitive_text()` and `redact_vpn_log()` scrub private keys, certificates, passwords, and tokens before persisting logs or returning OpenVPN output.

---

## Database Schema (SQLite + Alembic)

Managed by SQLAlchemy 2.x and Alembic (`database/migrations/versions/3f8b6ed1c13c_initial_phase1_schema.py`):

`users` · `devices` · `virtual_machines` · `vpn_sessions` · `network_interfaces` · `htb_targets` · `challenge_sessions` · `scan_history` · `command_history` · `ctf_notes` · `flags` · `writeups` · `daily_progress` · `audit_logs` · `application_settings`

---

## Project Structure

```text
HTB-Connect/
├── desktop/                     # Electron + React + TypeScript + Tailwind + xterm.js
│   ├── electron/                # Main process (IPC token, packaged backend lifecycle) & preload
│   ├── scripts/                 # esbuild bundling script for Electron main/preload
│   └── src/
│       ├── components/          # Sidebar, TopBar, StatusCard
│       ├── hooks/               # WebSocket + REST dashboard telemetry hook
│       ├── pages/               # All 12 functional workspace pages
│       ├── services/            # Typed API client with X-HTB-Token injection
│       ├── styles/              # Tailwind CSS + SOC theme styles
│       └── types/               # Shared TypeScript interfaces
├── backend/                     # FastAPI + SQLAlchemy + Paramiko + psutil
│   ├── app/
│   │   ├── api/                 # REST routers & /ws/status + /ws/terminal WebSockets
│   │   ├── core/                # Config, frozen-path resolution, security & redaction
│   │   ├── database/            # SQLite engine + PRAGMA foreign_keys/WAL session
│   │   ├── models/              # 15 relational ORM models
│   │   ├── schemas/             # Pydantic v2 request/response contracts
│   │   └── services/            # VBox, SSH, VPN, Network, Terminal, Target, Recon, CTF, Progress
│   ├── alembic.ini
│   ├── requirements.txt
│   └── run_backend.py           # PyInstaller standalone entrypoint
├── kali-agent/                  # Zero-dependency Python agent deployed to Kali over SFTP
│   └── agent/
│       ├── network/             # ip addr/route/link, nmcli, ss, DNS, ping, port-check, traceroute
│       ├── recon/               # Parameterized nmap & smbclient runner
│       ├── security/            # IP, interface, and port validators
│       ├── vpn/                 # OpenVPN daemon control, tun0 & error detection, log redaction
│       ├── cli.py
│       └── system_health.py     # /proc & disk telemetry
├── database/migrations/         # Alembic migration environment & revisions
├── scripts/                     # Windows setup/dev/build & Kali setup scripts
├── documentation/               # architecture.md, installation.md, api.md, security.md
└── tests/                       # Phase 1–6 pytest integration & security test suite
```

---

## Installation & Usage

### 1. Windows Host Setup (Run in Windows PowerShell)

```powershell
cd HTB-Connect
.\scripts\setup-windows.ps1
```

Start the development environment (FastAPI on `127.0.0.1:8765` + Vite + Electron):

```powershell
.\scripts\start-development.ps1
```

Build the standalone Windows backend (`htb-connect-backend.exe` via PyInstaller) and Windows installer (`HTB Connect Setup 0.1.0.exe` + portable `.exe` via `electron-builder`):

```powershell
.\scripts\build-windows.ps1
```

### 2. Kali Linux Guest Setup (Run INSIDE your Kali VM)

> Never execute Kali guest scripts on Windows, and never overwrite existing `.ovpn` or SSH keys.

```bash
chmod +x scripts/setup-kali.sh
./scripts/setup-kali.sh
```

Then inside **HTB Connect → Virtual Machine Manager** on Windows:
1. Click **Select as Kali** on your detected VirtualBox Kali VM.
2. Enter your Kali IP (`ip -brief addr` or detected guest IP) and Kali username.
3. Generate and install your Ed25519 key, click **Test SSH Connection**, and click **Deploy Kali Agent**.

---

## Verification & Testing

Run the full backend & security test suite (Windows PowerShell):

```powershell
cd HTB-Connect\backend
.\.venv\Scripts\python.exe -m pytest ..\tests -v
.\.venv\Scripts\alembic.exe check
```

Run desktop typecheck & production bundle check:

```powershell
cd HTB-Connect\desktop
npm run typecheck
npm run build
```

---

## Repository Branches

- `main` — stable production release
- `staging` — pre-release verification branch
- `develop` — active development integration branch
- `release/v0.1.0` — Phase 1–6 release snapshot

---

## Documentation

- [Architecture Overview](documentation/architecture.md)
- [Installation Guide](documentation/installation.md)
- [REST & WebSocket API Reference](documentation/api.md)
- [Security Controls](documentation/security.md)
