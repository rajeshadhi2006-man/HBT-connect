"""Unified one-click Quick Connect orchestration: VM -> SSH/Agent -> HTB VPN."""

import os
import re
import subprocess
from sqlalchemy.orm import Session

from app.services.ssh_service import (
    bootstrap_ssh_key_with_password,
    deploy_kali_agent,
    ensure_ed25519_keypair,
    get_kali_connection_info,
    save_kali_connection_info,
    test_ssh_connection,
)
from app.services.target_service import list_targets
from app.services.vbox_manager import get_detailed_vms, select_kali_vm, start_vm
from app.services.vpn_service import (
    connect_vpn,
    get_vpn_status,
    import_ovpn_profile,
    list_vpn_profiles,
)

_ARP_LINE_RE = re.compile(r"^\s*([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+)\s+([0-9a-fA-F:-]{17})\s+")


def _lookup_ip_by_mac_arp(mac_hex: str | None) -> str | None:
    """Best-effort read-only Windows ARP lookup matching a VirtualBox NIC MAC address."""
    if not mac_hex or len(mac_hex) != 12:
        return None
    target_mac = "-".join(mac_hex[i : i + 2].lower() for i in range(0, 12, 2))
    try:
        cmd = ["arp", "-a"] if os.name == "nt" else ["ip", "neigh"]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=4, shell=False)
        if proc.returncode != 0:
            return None
        for line in proc.stdout.splitlines():
            m = _ARP_LINE_RE.match(line)
            if m:
                ip_addr = m.group(1)
                mac_norm = m.group(2).lower().replace(":", "-")
                if mac_norm == target_mac:
                    return ip_addr
    except (subprocess.SubprocessError, OSError):
        pass
    return None


def suggest_kali_vm(vms: list[dict]) -> dict | None:
    """Pick selected Kali VM, or auto-suggest a VM matching 'kali', or first accessible VM."""
    selected = next((v for v in vms if v.get("is_kali_selected")), None)
    if selected:
        return selected
    accessible = [v for v in vms if v.get("name") != "<inaccessible>"]
    kali_named = next((v for v in accessible if "kali" in v.get("name", "").lower()), None)
    return kali_named or (accessible[0] if accessible else None)


def _infer_vm_ip_hint(vm: dict | None) -> str | None:
    if not vm:
        return None
    if vm.get("guest_ips"):
        return vm["guest_ips"][0]
    if vm.get("guest_ip"):
        return vm["guest_ip"]
    for nic in vm.get("network_adapters", []):
        if nic.get("mode") == "nat":
            for rule in nic.get("nat_forwards", []):
                if ",22" in rule:
                    return "127.0.0.1"
        ip_from_arp = _lookup_ip_by_mac_arp(nic.get("mac"))
        if ip_from_arp:
            return ip_from_arp
    return None


def get_quickstart_state(db: Session) -> dict:
    """Aggregate VM, SSH, VPN, and active target status in a single simple payload."""
    vms = get_detailed_vms(db)
    suggested_vm = suggest_kali_vm(vms)
    conn = get_kali_connection_info(db)
    profiles = list_vpn_profiles(db)
    targets = list_targets(db)

    vpn_status = None
    if conn.get("agent_status") == "connected":
        try:
            vpn_status = get_vpn_status(db)
        except Exception:
            vpn_status = None

    ip_hint = conn.get("ssh_host") or _infer_vm_ip_hint(suggested_vm)
    active_target = next((t for t in targets if t.status == "in_progress"), None) or (
        targets[0] if targets else None
    )

    return {
        "vms": [
            {
                "vbox_uuid": v["vbox_uuid"],
                "name": v["name"],
                "state": v["state"],
                "is_kali_selected": v["is_kali_selected"],
                "ip_hint": _infer_vm_ip_hint(v),
            }
            for v in vms
            if v.get("name") != "<inaccessible>"
        ],
        "suggested_vm_uuid": suggested_vm["vbox_uuid"] if suggested_vm else None,
        "ssh": {
            "host": ip_hint,
            "port": conn.get("ssh_port") or 22,
            "username": conn.get("ssh_username") or "kali",
            "public_key": conn.get("public_key"),
            "agent_status": conn.get("agent_status") or "not_configured",
        },
        "vpn_profiles": profiles,
        "vpn_status": vpn_status,
        "active_target": {
            "id": active_target.id,
            "name": active_target.name,
            "target_ip": active_target.target_ip,
            "status": active_target.status,
        }
        if active_target
        else None,
    }


def run_one_click_connect(
    db: Session,
    *,
    vbox_uuid: str | None = None,
    ssh_host: str | None = None,
    ssh_port: int = 22,
    ssh_username: str = "kali",
    ssh_password: str | None = None,
    ovpn_profile_name: str | None = None,
    ovpn_content: str | None = None,
) -> dict:
    """Execute the full VM -> SSH -> Agent -> HTB VPN pipeline in one call."""
    steps: list[dict] = []

    # 1. Select Kali VM
    vms = get_detailed_vms(db)
    chosen = (
        next((v for v in vms if v["vbox_uuid"] == vbox_uuid), None)
        if vbox_uuid
        else suggest_kali_vm(vms)
    )
    if chosen is None:
        raise ValueError("No VirtualBox VM found. Create or register your Kali VM in VirtualBox first.")

    vm_record = select_kali_vm(db, chosen["vbox_uuid"])
    steps.append({"step": "select_vm", "ok": True, "detail": f"Selected VM: {vm_record.name}"})

    # 2. Start VM if stopped
    if chosen["state"] != "running":
        start_res = start_vm(db, vm_record.vbox_uuid, mode="gui")
        steps.append({"step": "start_vm", "ok": True, "detail": start_res["message"]})
    else:
        steps.append({"step": "start_vm", "ok": True, "detail": "Kali VM is already running."})

    # 3. Resolve SSH host and save config
    resolved_host = (ssh_host or "").strip() or vm_record.guest_ip or _infer_vm_ip_hint(chosen)
    if not resolved_host:
        raise ValueError(
            "Could not auto-detect Kali IP yet. Enter your Kali IP (check `ip -brief addr` inside Kali) and retry."
        )

    ensure_ed25519_keypair()
    save_kali_connection_info(
        db,
        ssh_host=resolved_host,
        ssh_port=ssh_port,
        ssh_username=ssh_username.strip() or "kali",
    )
    steps.append(
        {
            "step": "configure_ssh",
            "ok": True,
            "detail": f"Configured {ssh_username}@{resolved_host}:{ssh_port}",
        }
    )

    # 4. Install Ed25519 key if one-time password provided, then test key auth
    if ssh_password and ssh_password.strip():
        bootstrap_ssh_key_with_password(db, ssh_password)
        steps.append(
            {
                "step": "install_ssh_key",
                "ok": True,
                "detail": "Installed Ed25519 key into Kali ~/.ssh/authorized_keys.",
            }
        )

    ssh_res = test_ssh_connection(db)
    steps.append(
        {
            "step": "test_ssh",
            "ok": True,
            "detail": f"SSH authenticated ({ssh_res['remote_identity']})",
        }
    )

    # 5. Deploy Kali Agent
    deploy_res = deploy_kali_agent(db)
    steps.append(
        {
            "step": "deploy_agent",
            "ok": True,
            "detail": f"Kali agent deployed ({deploy_res['files_uploaded']} files).",
        }
    )

    # 6. Import & Connect HTB VPN if requested
    vpn_res = None
    target_profile = ovpn_profile_name
    if ovpn_content and ovpn_content.strip():
        meta = import_ovpn_profile(db, ovpn_profile_name or "htb_lab.ovpn", ovpn_content)
        target_profile = meta["name"]
        steps.append(
            {
                "step": "import_vpn",
                "ok": True,
                "detail": f"Encrypted and imported {meta['name']}",
            }
        )

    if target_profile:
        vpn_res = connect_vpn(db, target_profile)
        steps.append(
            {
                "step": "connect_vpn",
                "ok": vpn_res.get("status") == "connected",
                "detail": vpn_res.get("error_message")
                or f"VPN {vpn_res.get('status')} (IP: {vpn_res.get('vpn_ip') or 'pending'})",
            }
        )

    return {
        "connected": True,
        "kali_ip": resolved_host,
        "vm_name": vm_record.name,
        "vpn_status": vpn_res,
        "steps": steps,
    }
