"""Authorized reconnaissance preview, validation, and Kali execution service."""

import ipaddress
import re
import shlex
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ctf_models import CommandHistory, HtbTarget, ScanHistory
from app.services.audit_service import record_audit_log
from app.services.ssh_service import exec_kali_agent
from app.services.target_service import get_target

_PORT_SPEC_RE = re.compile(r"^[0-9,-]{1,64}$")

RECON_PROFILES = {
    "nmap_discovery": {
        "tool": "nmap",
        "label": "Host Discovery (nmap -sn)",
        "build": lambda ip, _ports: ["nmap", "-sn", ip],
    },
    "nmap_service": {
        "tool": "nmap",
        "label": "Service & Default NSE Scan (nmap -sC -sV)",
        "build": lambda ip, _ports: ["nmap", "-sC", "-sV", ip],
    },
    "nmap_service_pn": {
        "tool": "nmap",
        "label": "Ping-Safe Service Scan (nmap -Pn -sC -sV)",
        "build": lambda ip, _ports: ["nmap", "-Pn", "-sC", "-sV", "--top-ports", "1000", ip],
    },
    "nmap_full_ports": {
        "tool": "nmap",
        "label": "Full TCP Port Scan (nmap -p-)",
        "build": lambda ip, _ports: ["nmap", "-p-", "-T4", ip],
    },
    "nmap_custom_ports": {
        "tool": "nmap",
        "label": "Custom Port Service Scan",
        "build": lambda ip, ports: ["nmap", "-sC", "-sV", "-p", ports or "21,22,80,443,445", ip],
    },
    "smb_enum": {
        "tool": "smbclient",
        "label": "SMB Share Enumeration (smbclient -L)",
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


def list_recon_profiles() -> list[dict]:
    """Return available authorized reconnaissance profiles."""
    return [
        {"id": key, "tool": val["tool"], "label": val["label"]}
        for key, val in RECON_PROFILES.items()
    ]


def validate_authorized_target_ip(target: HtbTarget) -> str:
    """Validate that the registered HTB target has a private/HTB-lab IP address."""
    if not target.target_ip:
        raise ValueError(f"Target '{target.name}' does not have a configured Target IP.")
    ip_obj = ipaddress.ip_address(target.target_ip.strip())
    if ip_obj.is_loopback or ip_obj.is_multicast or not ip_obj.is_private:
        raise ValueError(
            f"Refusing scan against non-lab IP {ip_obj}. Only private/HTB VPN lab target IPs are permitted."
        )
    return str(ip_obj)


def preview_recon_command(
    db: Session,
    *,
    target_id: int,
    profile: str,
    ports: str | None = None,
) -> dict:
    """Validate inputs and return the exact command preview before execution."""
    if profile not in RECON_PROFILES:
        raise ValueError(f"Unknown reconnaissance profile: {profile}")

    target = get_target(db, target_id)
    target_ip = validate_authorized_target_ip(target)

    clean_ports = None
    if ports:
        stripped = ports.strip()
        if not _PORT_SPEC_RE.match(stripped):
            raise ValueError("Invalid port list. Use digits, commas, and hyphens only.")
        clean_ports = stripped

    spec = RECON_PROFILES[profile]
    argv = spec["build"](target_ip, clean_ports)
    return {
        "target_id": target.id,
        "target_name": target.name,
        "target_ip": target_ip,
        "profile": profile,
        "tool": spec["tool"],
        "command_preview": shlex.join(argv),
    }


def execute_recon_scan(
    db: Session,
    *,
    target_id: int,
    profile: str,
    ports: str | None = None,
    timeout_seconds: int = 120,
    confirm: bool = False,
) -> ScanHistory:
    """Execute a confirmed reconnaissance profile inside Kali and record scan/command history."""
    if not confirm:
        raise ValueError("Explicit user confirmation is required before running a reconnaissance scan.")

    preview = preview_recon_command(db, target_id=target_id, profile=profile, ports=ports)
    bounded_timeout = max(10, min(int(timeout_seconds), 300))

    args = [
        "recon",
        "--profile",
        profile,
        "--target-ip",
        preview["target_ip"],
        "--timeout",
        str(bounded_timeout),
    ]
    if ports and ports.strip():
        args.extend(["--ports", ports.strip()])

    scan_record = ScanHistory(
        target_id=target_id,
        tool_name=preview["tool"],
        command_executed=preview["command_preview"],
        target_ip=preview["target_ip"],
        status="running",
    )
    db.add(scan_record)
    db.commit()
    db.refresh(scan_record)

    try:
        result, _ = exec_kali_agent(db, args, timeout=bounded_timeout + 15)
        scan_record.status = result.get("status", "completed")
        scan_record.exit_code = result.get("exit_code")
        scan_record.duration_ms = result.get("duration_ms")
        scan_record.output_text = result.get("output", "")
    except Exception as exc:
        scan_record.status = "error"
        scan_record.exit_code = -1
        scan_record.output_text = str(exc)

    db.add(
        CommandHistory(
            target_id=target_id,
            session_id="recon",
            command=preview["command_preview"],
            executed_on="kali",
            exit_code=scan_record.exit_code,
            output_preview=(scan_record.output_text or "")[:1000],
        )
    )
    db.commit()
    db.refresh(scan_record)

    record_audit_log(
        db,
        actor="operator",
        action="recon_scan_executed",
        resource_type="scan_history",
        resource_id=str(scan_record.id),
        status="success" if scan_record.status == "completed" else "error",
        details=f"Executed '{preview['command_preview']}' -> {scan_record.status}",
    )
    return scan_record


def list_scan_history(db: Session, target_id: int | None = None) -> list[ScanHistory]:
    stmt = select(ScanHistory).order_by(ScanHistory.id.desc())
    if target_id is not None:
        stmt = stmt.where(ScanHistory.target_id == target_id)
    return list(db.scalars(stmt.limit(100)).all())
