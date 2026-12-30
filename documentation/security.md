# HTB Connect — Security Architecture & Controls

1. **Local API & WebSocket Authentication**
   - FastAPI binds strictly to `127.0.0.1` by default.
   - All `/api/v1/*` endpoints (except `/api/v1/health`) require `X-HTB-Token` verified with constant-time `hmac.compare_digest`.
   - WebSockets (`/ws/status` and `/ws/terminal/{session_id}`) require a valid `?token=` query parameter before accepting the socket.
   - In Electron, the session token is generated or read in the main process and delivered to the sandboxed renderer strictly via `contextBridge` IPC.

2. **Electron Process Isolation**
   - `nodeIntegration: false`, `contextIsolation: true`, `sandbox: true`.
   - Strict Content Security Policy in `desktop/index.html`.

3. **Authenticated SSH & TOFU Pinning**
   - Ed25519 keypairs are generated locally in `backend/.keys/` with private keys never exposed via API or UI.
   - SSH connections enforce Trust-On-First-Use (`TofuHostKeyPolicy`) pinned against `Device.fingerprint`.
   - Kali commands execute strictly inside the selected Kali VM over authenticated SSH; no unauthenticated remote HTTP/TCP RCE service is exposed on Kali.

4. **Encrypted Secrets & Redaction**
   - Imported `.ovpn` files (`backend/.vpn_profiles/*.enc`) and captured CTF flags (`flags.encrypted_value`) are encrypted at rest using Fernet (`cryptography`).
   - Flags are masked by default (`masked_preview`) and require explicit operator confirmation (`confirm: true`) + audit logging to reveal.
   - `.ovpn` validator blocks arbitrary `up`/`down`/`script-security` hooks.
   - Dual-layer redaction strips private keys, certificates, and credentials from OpenVPN logs and terminal command history.

5. **Input Validation & Authorized Scope**
   - `VBoxManage` and Kali agent commands run with `shell=False` argument lists and strict timeouts.
   - VirtualBox UUIDs, Linux interface names, IP addresses, and port specifications are strictly validated.
   - Reconnaissance scans require a registered target in `htb_targets`, private/HTB lab IP validation (blocking public IPs), command preview, and explicit confirmation.
   - Destructive operations (VM shutdown/restart, profile/target deletion, flag reveal, recon execution) require confirmation and are logged to `audit_logs`.
