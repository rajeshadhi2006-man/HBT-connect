"""Safe, parameterized reconnaissance execution inside Kali Linux (shell=False)."""

import re
import shlex
import shutil
import subprocess
import time

from agent.security.validator import validate_ip_address

_PORT_SPEC_RE = re.compile(r"^[0-9,-]{1,64}$")

RECON_PROFILES = {
    "nmap_discovery": {
        "tool": "nmap",
        "label": "Host Discovery (Ping Sweep)",
        "build": lambda ip, _ports: ["nmap", "-sn", ip],
    },
    "nmap_service": {
        "tool": "nmap",
        "label": "Service & Default NSE Scan",
        "build": lambda ip, _ports: ["nmap", "-sC", "-sV", ip],
    },
    "nmap_service_pn": {
        "tool": "nmap",
        "label": "Service & Default NSE Scan (-Pn, Ping-Safe)",
        "build": lambda ip, _ports: ["nmap", "-Pn", "-sC", "-sV", "--top-ports", "1000", ip],
    },
    "nmap_full_ports": {
        "tool": "nmap",
        "label": "Full TCP Port Scan (-p-)",
        "build": lambda ip, _ports: ["nmap", "-p-", "-T4", ip],
    },
    "nmap_custom_ports": {
        "tool": "nmap",
        "label": "Custom Port Service Scan",
        "build": lambda ip, ports: ["nmap", "-sC", "-sV", "-p", ports or "21,22,80,443,445", ip],
    },
    "smb_enum": {
        "tool": "smbclient",
        "label": "SMB Share Enumeration (Anonymous)",
        "build": lambda ip, _ports: ["smbclient", "-L", f"//{ip}", "-N"],
    },
    "http_identify": {
        "tool": "nmap",
        "label": "HTTP Service Identification",
        "build": lambda ip, _ports: [
            "nmap",
            "-p",
            "80,443,8080,8443",
            "--script",
            "http-title,http-headers,http-methods",
            ip,
        ],
    },
    "dns_enum": {
        "tool": "nmap",
        "label": "DNS Service Enumeration",
        "build": lambda ip, _ports: ["nmap", "-p", "53", "-sU", "-sT", "--script", "dns-nsid", ip],
    },
}


def build_recon_command(profile: str, target_ip: str, ports: str | None = None) -> tuple[str, list[str]]:
    """Build and validate a parameterized reconnaissance argv list."""
    if profile not in RECON_PROFILES:
        raise ValueError(f"Unsupported reconnaissance profile: {profile!r}")

    clean_ip = validate_ip_address(target_ip)
    clean_ports = None
    if ports:
        stripped = ports.strip()
        if not _PORT_SPEC_RE.match(stripped):
            raise ValueError("Invalid port specification. Use digits, commas, and hyphens only.")
        clean_ports = stripped

    spec = RECON_PROFILES[profile]
    argv = spec["build"](clean_ip, clean_ports)
    return spec["tool"], argv


def run_recon_command(
    profile: str,
    target_ip: str,
    ports: str | None = None,
    timeout_seconds: int = 120,
) -> dict:
    """Execute an authorized reconnaissance profile inside Kali with timeout enforcement."""
    tool, argv = build_recon_command(profile, target_ip, ports=ports)
    if shutil.which(argv[0]) is None:
        return {
            "tool": tool,
            "command": shlex.join(argv),
            "status": "error",
            "exit_code": 127,
            "duration_ms": 0,
            "output": f"Required tool '{argv[0]}' is not installed on Kali.",
        }

    bounded_timeout = max(5, min(int(timeout_seconds), 300))
    started = time.monotonic()
    try:
        proc = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=bounded_timeout,
            shell=False,
        )
        duration_ms = int((time.monotonic() - started) * 1000)
        combined = "\n".join(part for part in (proc.stdout.strip(), proc.stderr.strip()) if part)
        return {
            "tool": tool,
            "command": shlex.join(argv),
            "status": "completed" if proc.returncode == 0 else "failed",
            "exit_code": proc.returncode,
            "duration_ms": duration_ms,
            "output": combined or "(no output)",
        }
    except subprocess.TimeoutExpired as exc:
        duration_ms = int((time.monotonic() - started) * 1000)
        partial = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        return {
            "tool": tool,
            "command": shlex.join(argv),
            "status": "timeout",
            "exit_code": -1,
            "duration_ms": duration_ms,
            "output": (partial + f"\n[TIMEOUT after {bounded_timeout}s]").strip(),
        }
