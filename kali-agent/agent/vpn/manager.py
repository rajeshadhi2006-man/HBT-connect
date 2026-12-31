"""Safe OpenVPN profile execution, PID/tun0 tracking, and secret-redacted log inspection."""

import os
import re
import shutil
import signal
import subprocess
import time
from pathlib import Path

from agent.network.interfaces import get_tun0_summary

AGENT_HOME = Path.home() / ".htb-connect-agent"
OVPN_DIR = AGENT_HOME / "ovpn"
RUN_DIR = AGENT_HOME / "run"
PID_FILE = RUN_DIR / "openvpn.pid"
LOG_FILE = RUN_DIR / "openvpn.log"

_SAFE_PROFILE_RE = re.compile(r"^[a-zA-Z0-9_.-]{1,80}$")

_REDACT_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(r"-----BEGIN CERTIFICATE-----[\s\S]*?-----END CERTIFICATE-----"),
    re.compile(r"(?i)(password|passwd|auth-user-pass|secret|token|private key)\s*[:=]?\s*\S*"),
]


def redact_vpn_log(text: str) -> str:
    """Scrub private keys, certificates, and credentials from OpenVPN log text."""
    cleaned = text
    for pattern in _REDACT_PATTERNS:
        cleaned = pattern.sub("[REDACTED]", cleaned)
    return cleaned


def validate_profile_filename(name: str) -> str:
    """Validate an .ovpn filename safely inside OVPN_DIR."""
    base = Path(name).name
    if not _SAFE_PROFILE_RE.match(base) or not base.endswith(".ovpn"):
        raise ValueError(f"Invalid .ovpn profile filename: {name!r}")
    return base


def _read_pid() -> int | None:
    try:
        raw = PID_FILE.read_text(encoding="utf-8").strip()
        return int(raw) if raw.isdigit() else None
    except OSError:
        return None


def _is_pid_running(pid: int | None) -> bool:
    if not pid or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        # OpenVPN runs as root via sudo, so signal 0 from the unprivileged kali user
        # raises PermissionError while the daemon process is still alive.
        return True
    except OSError:
        return False


def _detect_log_errors(log_text: str) -> str | None:
    """Inspect recent OpenVPN logs for authentication or tunnel errors."""
    checks = [
        ("AUTH_FAILED", "HTB OpenVPN authentication failed (check .ovpn credentials or regenerate profile)."),
        ("auth-failure", "OpenVPN authentication failure reported."),
        ("TLS Error", "TLS handshake error with HTB VPN gateway."),
        ("Cannot open TUN/TAP", "Cannot open TUN/TAP device (ensure root/sudo privileges for openvpn)."),
        ("Options error", "OpenVPN configuration options error."),
        ("Connection refused", "VPN gateway refused connection."),
    ]
    for needle, message in checks:
        if needle.lower() in log_text.lower():
            return message
    return None


def get_vpn_logs(tail_lines: int = 80) -> dict:
    """Return redacted OpenVPN log tail and detected error classification."""
    if not LOG_FILE.is_file():
        return {"lines": [], "detected_error": None}
    try:
        all_lines = LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return {"lines": ["[OpenVPN log exists but is not readable by current user; reconnect VPN to recreate log.]"], "detected_error": None}

    tail = all_lines[-max(1, min(tail_lines, 300)) :]
    redacted_lines = [redact_vpn_log(line) for line in tail]
    error_msg = _detect_log_errors("\n".join(redacted_lines))
    return {"lines": redacted_lines, "detected_error": error_msg}


def get_vpn_status() -> dict:
    """Return live OpenVPN process state, tun0 interface status, and log errors."""
    tun_summary = get_tun0_summary()
    pid = _read_pid()
    pid_alive = _is_pid_running(pid)
    logs = get_vpn_logs(tail_lines=40)

    if tun_summary["tun0_present"] and tun_summary["vpn_ip"] and (tun_summary["openvpn_running"] or pid_alive):
        state = "connected"
    elif logs["detected_error"] and not tun_summary["tun0_present"]:
        state = "error"
    elif tun_summary["openvpn_running"] or pid_alive:
        state = "connecting"
    else:
        state = "disconnected"

    return {
        "status": state,
        "pid": pid if pid_alive else (tun_summary["openvpn_pids"][0] if tun_summary["openvpn_pids"] else None),
        "tun0_present": tun_summary["tun0_present"],
        "tun0_state": tun_summary["tun0_state"],
        "vpn_ip": tun_summary["vpn_ip"],
        "openvpn_running": tun_summary["openvpn_running"] or pid_alive,
        "error_message": logs["detected_error"],
    }


def _resolve_openvpn_bin() -> str:
    return shutil.which("openvpn") or "/usr/sbin/openvpn"


def _resolve_kill_bin() -> str:
    for candidate in ("/usr/bin/kill", "/bin/kill"):
        if os.path.exists(candidate):
            return candidate
    return "/usr/bin/kill"


def _run_privileged(args: list[str], timeout: int = 10) -> subprocess.CompletedProcess:
    """Run command directly as root or non-interactively via sudo -n."""
    cmd = args if os.geteuid() == 0 else ["sudo", "-n", *args]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, shell=False)


def disconnect_vpn() -> dict:
    """Terminate running OpenVPN processes managed by HTB Connect."""
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    stopped_pids: list[int] = []

    pid = _read_pid()
    tun_summary = get_tun0_summary()
    candidate_pids = set(tun_summary.get("openvpn_pids", []))
    if pid:
        candidate_pids.add(pid)

    kill_bin = _resolve_kill_bin()
    for target_pid in candidate_pids:
        if not _is_pid_running(target_pid):
            continue
        try:
            if os.geteuid() == 0:
                os.kill(target_pid, signal.SIGTERM)
            else:
                _run_privileged([kill_bin, "-TERM", str(target_pid)], timeout=5)
            stopped_pids.append(target_pid)
        except OSError:
            continue

    if PID_FILE.is_file():
        try:
            PID_FILE.unlink()
        except OSError:
            pass

    time.sleep(0.5)
    status = get_vpn_status()
    status["stopped_pids"] = stopped_pids
    return status


def connect_vpn(profile_filename: str, wait_seconds: int = 8) -> dict:
    """Start OpenVPN in daemon mode inside Kali using a validated .ovpn file."""
    safe_name = validate_profile_filename(profile_filename)
    config_path = OVPN_DIR / safe_name
    if not config_path.is_file():
        raise FileNotFoundError(f"OpenVPN profile not found on Kali: {config_path}")

    RUN_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(RUN_DIR, 0o700)

    # Ensure previous OpenVPN daemon is cleanly stopped before starting a new one.
    current = get_vpn_status()
    if current["openvpn_running"]:
        disconnect_vpn()

    # Unlink any previously root-owned log/pid files (parent RUN_DIR is owned by current user)
    # and pre-create them owned by current user so OpenVPN keeps user-readable/writable ownership.
    for managed_file in (LOG_FILE, PID_FILE):
        try:
            if managed_file.exists() or managed_file.is_symlink():
                managed_file.unlink()
        except OSError:
            pass
        managed_file.write_text("", encoding="utf-8")
        os.chmod(managed_file, 0o600)

    proc = _run_privileged(
        [
            _resolve_openvpn_bin(),
            "--config",
            str(config_path),
            "--daemon",
            "htb-connect-vpn",
            "--writepid",
            str(PID_FILE),
            "--log",
            str(LOG_FILE),
        ],
        timeout=15,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip()
        if "a password is required" in err.lower() or "sudo" in err.lower():
            raise PermissionError(
                "Passwordless sudo is required for OpenVPN on Kali. Configure /etc/sudoers.d/htb-connect via scripts/setup-kali.sh."
            )
        raise RuntimeError(redact_vpn_log(err) or "Failed to launch OpenVPN.")

    deadline = time.monotonic() + max(2, min(wait_seconds, 20))
    status = get_vpn_status()
    while time.monotonic() < deadline:
        status = get_vpn_status()
        if status["status"] in {"connected", "error"}:
            break
        time.sleep(1.0)

    return status
