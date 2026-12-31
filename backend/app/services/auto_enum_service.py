"""Automated authorized HTB target enumeration and CTF workspace preparation."""

import re
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ctf_models import CtfNote, HtbTarget
from app.services.audit_service import record_audit_log
from app.services.ctf_service import create_note, create_or_update_writeup, generate_target_writeup_template
from app.services.recon_service import execute_recon_scan, validate_authorized_target_ip
from app.services.target_service import get_target, start_challenge_session, update_target
from app.services.vpn_service import connect_vpn, get_vpn_status, list_vpn_profiles

_OPEN_PORT_RE = re.compile(r"^(\d{1,5})/(tcp|udp)\s+open\s+([^\s]+)(.*)$", re.MULTILINE)


def parse_nmap_open_ports(nmap_output: str) -> list[dict]:
    """Extract open ports and service banners from Nmap stdout."""
    ports: list[dict] = []
    for match in _OPEN_PORT_RE.finditer(nmap_output or ""):
        ports.append(
            {
                "port": int(match.group(1)),
                "proto": match.group(2),
                "service": match.group(3).strip(),
                "banner": match.group(4).strip(),
            }
        )
    return ports


def build_next_steps_guide(target: HtbTarget, open_ports: list[dict]) -> str:
    """Generate ethical, educational next enumeration suggestions based on discovered ports."""
    ip = target.target_ip or "<TARGET_IP>"
    lines = [f"Automated initial triage for **{target.name}** (`{ip}`):", ""]
    port_nums = {p["port"] for p in open_ports}

    if not open_ports:
        lines.append("- No top-1000 TCP ports responded. Consider running a full `-p-` scan (`nmap_full_ports`) or checking `tun0` VPN connectivity.")
        return "\n".join(lines)

    for p in open_ports:
        lines.append(f"- `{p['port']}/{p['proto']}` **{p['service']}** {p['banner']}")

    lines.append("")
    lines.append("### Recommended Manual Follow-Ups")
    if 445 in port_nums or 139 in port_nums:
        lines.append(f"- SMB detected: inspect anonymous shares (`smbclient -L //{ip} -N`) or `smbmap -H {ip}`.")
    if 80 in port_nums or 443 in port_nums or 8080 in port_nums or 8443 in port_nums:
        lines.append(f"- HTTP/HTTPS detected: inspect web headers/directories (`whatweb http://{ip}` / `gobuster dir -u http://{ip}`).")
    if 21 in port_nums:
        lines.append(f"- FTP detected: check anonymous login (`ftp {ip}`).")
    if 22 in port_nums:
        lines.append(f"- SSH detected: look for valid usernames/keys discovered during web/SMB enumeration.")
    if 53 in port_nums:
        lines.append(f"- DNS detected: check zone transfers / hostname resolution (`dig @{ip}`).")
    return "\n".join(lines)


def auto_enumerate_htb_target(
    db: Session,
    *,
    target_id: int,
    confirm: bool = False,
) -> dict:
    """Run an authorized multi-stage Kali enumeration pipeline on a registered HTB lab target."""
    if not confirm:
        raise ValueError("Confirmation required to start automated HTB target enumeration.")

    target = get_target(db, target_id)
    target_ip = validate_authorized_target_ip(target)
    executed_steps: list[dict] = []

    # 1. Ensure HTB VPN tun0 is connected inside Kali
    vpn = get_vpn_status(db)
    if vpn.get("status") != "connected":
        profiles = list_vpn_profiles(db)
        if not profiles:
            raise ValueError("HTB VPN is disconnected and no .ovpn profile is imported.")
        vpn = connect_vpn(db, profiles[0]["name"])
        executed_steps.append(
            {
                "step": "ensure_vpn",
                "status": vpn.get("status"),
                "detail": f"Connected HTB VPN ({vpn.get('vpn_ip') or 'pending'})",
            }
        )
    else:
        executed_steps.append(
            {
                "step": "ensure_vpn",
                "status": "connected",
                "detail": f"HTB VPN active ({vpn.get('vpn_ip')})",
            }
        )

    # 2. Start challenge session timer
    session = start_challenge_session(db, target.id)
    executed_steps.append(
        {"step": "start_session", "status": "active", "detail": f"Started session #{session.id}"}
    )

    # 3. Run Ping-Safe Nmap Service Scan (-Pn -sC -sV --top-ports 1000)
    nmap_scan = execute_recon_scan(
        db,
        target_id=target.id,
        profile="nmap_service_pn",
        timeout_seconds=180,
        confirm=True,
    )
    open_ports = parse_nmap_open_ports(nmap_scan.output_text or "")
    services_summary = ", ".join(
        f"{p['port']}/{p['proto']} ({p['service']})" for p in open_ports
    ) or "None detected in top 1000 TCP"

    update_target(db, target.id, discovered_services=services_summary)
    executed_steps.append(
        {
            "step": "nmap_service_pn",
            "status": nmap_scan.status,
            "detail": f"Discovered {len(open_ports)} open port(s): {services_summary}",
        }
    )

    # 4. Run targeted safe follow-up enumeration based on open ports
    port_nums = {p["port"] for p in open_ports}
    followup_outputs: list[str] = []

    if 445 in port_nums or 139 in port_nums:
        smb_scan = execute_recon_scan(
            db, target_id=target.id, profile="smb_enum", timeout_seconds=45, confirm=True
        )
        executed_steps.append(
            {
                "step": "smb_enum",
                "status": smb_scan.status,
                "detail": "Ran anonymous SMB share listing (smbclient -L).",
            }
        )
        followup_outputs.append(f"### SMB Enumeration\n```\n{smb_scan.output_text or ''}\n```")

    if port_nums.intersection({80, 443, 8080, 8443}):
        http_scan = execute_recon_scan(
            db, target_id=target.id, profile="http_identify", timeout_seconds=60, confirm=True
        )
        executed_steps.append(
            {
                "step": "http_identify",
                "status": http_scan.status,
                "detail": "Ran HTTP service title & headers inspection.",
            }
        )
        followup_outputs.append(f"### HTTP Identification\n```\n{http_scan.output_text or ''}\n```")

    if 53 in port_nums:
        dns_scan = execute_recon_scan(
            db, target_id=target.id, profile="dns_enum", timeout_seconds=45, confirm=True
        )
        executed_steps.append(
            {
                "step": "dns_enum",
                "status": dns_scan.status,
                "detail": "Ran DNS service inspection.",
            }
        )
        followup_outputs.append(f"### DNS Inspection\n```\n{dns_scan.output_text or ''}\n```")

    # 5. Save structured CTF Notes & pre-populated Write-up template
    existing_auto = db.scalar(
        select(CtfNote).where(
            CtfNote.target_id == target.id,
            CtfNote.title == "Automated Initial Recon",
        )
    )
    if existing_auto is None:
        create_note(
            db,
            target_id=target.id,
            section="Enumeration",
            title="Automated Initial Recon",
            content_markdown=(
                f"### Nmap (`{nmap_scan.command_executed}`)\n```\n{nmap_scan.output_text or ''}\n```\n\n"
                + "\n\n".join(followup_outputs)
            ).strip(),
        )
        create_note(
            db,
            target_id=target.id,
            section="Findings",
            title="Recommended Next Steps",
            content_markdown=build_next_steps_guide(target, open_ports),
        )

    tpl = generate_target_writeup_template(db, target.id)
    create_or_update_writeup(
        db,
        target_id=target.id,
        title=tpl["title"],
        content_markdown=tpl["content_markdown"],
    )

    record_audit_log(
        db,
        actor="operator",
        action="htb_target_auto_enumerated",
        resource_type="htb_target",
        resource_id=str(target.id),
        details=f"Completed automated triage for {target.name} ({target_ip}): {services_summary}",
    )

    return {
        "target_id": target.id,
        "target_name": target.name,
        "target_ip": target_ip,
        "open_ports": open_ports,
        "discovered_services": services_summary,
        "steps": executed_steps,
        "nmap_output": nmap_scan.output_text,
    }
