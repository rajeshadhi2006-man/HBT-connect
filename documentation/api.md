# HTB Connect — API Reference (Phase 1)

Base URL: `http://127.0.0.1:8765`

## REST Endpoints

- `GET /api/v1/health`
  Returns backend health, SQLite connectivity, table count, and UTC timestamp.
- `GET /api/v1/dashboard/status`
  Returns real-time status for VirtualBox detection, Kali VM, VPN/`tun0`, network connectivity, Windows host CPU/RAM, active challenge progress, and recent `audit_logs`.
- `GET /api/v1/virtualbox/vms`
  Runs non-hardcoded VirtualBox detection (`VBoxManage list vms` / `runningvms`) and returns detected VMs.
- `GET /api/v1/audit-logs?limit=25`
  Returns recent audit log entries from SQLite.
- `GET /api/v1/settings`
  Returns non-encrypted settings stored in `application_settings`.
- `PUT /api/v1/settings`
  Upserts a setting key/value in `application_settings` and writes an audit log entry.

## Phase 2 Endpoints (VirtualBox & Kali SSH Agent)

- `GET /api/v1/virtualbox/vms/detailed`
  Returns detailed VirtualBox VM configurations (`showvminfo`), NIC adapters, NAT forwarding rules, and Guest Additions IPs.
- `POST /api/v1/virtualbox/vms/{vbox_uuid}/select`
  Marks a detected VirtualBox VM as the active Kali VM.
- `POST /api/v1/virtualbox/vms/{vbox_uuid}/start`
  Starts a VM (`{"mode": "gui" | "headless"}`).
- `POST /api/v1/virtualbox/vms/{vbox_uuid}/shutdown`
  Sends graceful ACPI shutdown (`{"confirm": true}` required).
- `POST /api/v1/virtualbox/vms/{vbox_uuid}/restart`
  Restarts a VM (`{"confirm": true}` required).
- `GET /api/v1/kali/connection` & `PUT /api/v1/kali/connection`
  Gets or updates SSH host, port, username, and key path for the selected Kali VM.
- `POST /api/v1/kali/ssh/generate-key`
  Generates/loads the local Ed25519 keypair and returns the public key and local key path.
- `POST /api/v1/kali/ssh/bootstrap-key`
  One-time password authentication to append the Ed25519 public key into Kali `~/.ssh/authorized_keys` (password is never persisted).
- `POST /api/v1/kali/ssh/test`
  Verifies key-based SSH authentication and pins/checks the host key fingerprint.
- `POST /api/v1/kali/agent/deploy`
  Uploads `kali-agent/agent` over SFTP to `~/.htb-connect-agent` and verifies `agent.cli status`.
- `GET /api/v1/kali/status`
  Queries live Kali system health, interfaces, and OpenVPN/`tun0` status over SSH.

## Phase 3 Endpoints (VPN Manager & Network Monitor)

- `GET /api/v1/vpn/profiles` & `POST /api/v1/vpn/profiles`
  Lists imported `.ovpn` metadata or validates, encrypts, and stores an HTB `.ovpn` config.
- `DELETE /api/v1/vpn/profiles/{profile_name}?confirm=true`
  Deletes an imported `.ovpn` profile.
- `GET /api/v1/vpn/status`, `POST /api/v1/vpn/connect`, `POST /api/v1/vpn/disconnect`, `POST /api/v1/vpn/retry`
  Manages OpenVPN inside Kali over SSH/SFTP, monitors `tun0`, and enforces safe retry cooldowns.
- `GET /api/v1/vpn/logs`
  Returns secret-redacted OpenVPN log tail and detected error status.
- `GET /api/v1/network/monitor`
  Inspects Kali interfaces, routing table, default gateway, DNS, `tun0`, and diagnostic snapshots.
- `POST /api/v1/network/ping`, `POST /api/v1/network/port-check`, & `POST /api/v1/network/traceroute`
  Runs validated ping, TCP port availability, and traceroute checks from inside Kali.

## Phase 4 Endpoints (Targets, Reconnaissance & Remote Terminal)

- `GET /api/v1/targets`, `POST /api/v1/targets`, `PUT /api/v1/targets/{id}`, `DELETE /api/v1/targets/{id}?confirm=true`
  Manages HTB targets with user-configurable IPs, service tracking, and completion dates.
- `POST /api/v1/targets/seed-dancing`
  Creates the `Dancing` (Tier 0 SMB) starter target without a hardcoded IP.
- `POST /api/v1/targets/{id}/sessions/start` & `POST /api/v1/targets/sessions/{session_id}/stop`
  Tracks challenge time and updates daily learning hours.
- `GET /api/v1/recon/profiles`, `POST /api/v1/recon/preview`, `POST /api/v1/recon/execute`, `GET /api/v1/recon/history`
  Previews and executes confirmed Kali reconnaissance scans against registered HTB lab targets only.
- `GET /api/v1/terminal/history`
  Returns logged Kali terminal command history.

## Phase 5 Endpoints (CTF Workspace, Flags, Write-ups & Daily Progress)

- `GET /api/v1/ctf/search?q=&tag=`
  Searches registered challenges by name, category, discovered services, or tags.
- `GET/POST/PUT/DELETE /api/v1/ctf/notes`
  Manages Markdown CTF enumeration, findings, and privilege escalation notes.
- `GET/POST/DELETE /api/v1/flags` & `POST /api/v1/flags/{id}/reveal`
  Stores Fernet-encrypted flags; default responses only return masked previews unless explicitly revealed with `{"confirm": true}`.
- `GET /api/v1/writeups/template/{target_id}`, `GET/POST /api/v1/writeups`, `POST /api/v1/writeups/{id}/export`
  Generates structured CTF templates, saves Markdown write-ups, and tracks export state.
- `GET /api/v1/progress/summary` & `PUT /api/v1/progress/daily`
  Tracks daily challenges, streaks, Easy/Medium/Hard statistics, learning hours, and 14-day history.

## WebSocket Endpoints

- `WS /ws/status`
  Pushes `DashboardStatusResponse` JSON payloads every 5 seconds.
- `WS /ws/terminal/{session_id}`
  Interactive SSH PTY terminal stream (`xterm-256color`) to the selected Kali VM.
