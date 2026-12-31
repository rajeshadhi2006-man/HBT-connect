"""Unified one-click Quick Connect orchestration: Auto-detect VM, IP, .ovpn -> SSH/Agent -> HTB VPN."""

import os
import re
import socket
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import paramiko
import psutil
from sqlalchemy.orm import Session

from app.services.audit_service import record_audit_log
from app.services.ssh_service import (
    bootstrap_ssh_key_with_password,
    deploy_kali_agent,
    ensure_ed25519_keypair,
    get_kali_connection_info,
    open_ssh_client,
    save_kali_connection_info,
    test_ssh_connection,
)
from app.services.target_service import list_targets
from app.services.vbox_detector import find_vboxmanage
from app.services.vbox_manager import get_detailed_vms, select_kali_vm, start_vm
from app.services.vpn_service import (
    connect_vpn,
    get_vpn_status,
    import_ovpn_profile,
    list_vpn_profiles,
)

_ARP_LINE_RE = re.compile(r"^\s*([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+)\s+([0-9a-fA-F:-]{17})\s+")


def _read_arp_ip(target_mac: str) -> str | None:
    try:
        cmd = ["arp", "-a"] if os.name == "nt" else ["ip", "neigh"]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=4, shell=False)
        if proc.returncode != 0:
            return None
        for line in proc.stdout.splitlines():
            m = _ARP_LINE_RE.match(line)
            if m and m.group(2).lower().replace(":", "-") == target_mac:
                return m.group(1)
    except (subprocess.SubprocessError, OSError):
        pass
    return None


def _lookup_ip_by_mac_arp(mac_hex: str | None, active_probe: bool = False) -> str | None:
    """Find a VirtualBox VM's bridged IP on the local LAN by matching its NIC MAC address."""
    if not mac_hex or len(mac_hex) != 12:
        return None
    target_mac = "-".join(mac_hex[i : i + 2].lower() for i in range(0, 12, 2))

    cached = _read_arp_ip(target_mac)
    if cached or not active_probe:
        return cached

    subnets: set[str] = set()
    for _iface, addrs in psutil.net_if_addrs().items():
        for addr in addrs:
            if (
                addr.family == socket.AF_INET
                and not addr.address.startswith("127.")
                and not addr.address.startswith("169.254.")
            ):
                subnets.add(".".join(addr.address.split(".")[:3]))

    if not subnets:
        return None

    def _probe(ip: str) -> None:
        for port in (22, 80):
            try:
                with socket.create_connection((ip, port), timeout=0.22):
                    return
            except OSError:
                continue

    candidates = [f"{net}.{host}" for net in subnets for host in range(1, 255)]
    with ThreadPoolExecutor(max_workers=64) as pool:
        list(pool.map(_probe, candidates))

    return _read_arp_ip(target_mac)


def discover_windows_ovpn_files() -> list[dict]:
    """Discover local .ovpn files in standard user directories without exposing contents."""
    home = Path.home()
    search_dirs = [home / "Downloads", home / "Desktop", home / "Documents"]
    found: list[dict] = []
    seen_paths: set[str] = set()

    for directory in search_dirs:
        if not directory.is_dir():
            continue
        try:
            for item in sorted(directory.glob("*.ovpn"), key=lambda p: p.stat().st_mtime, reverse=True):
                resolved = str(item.resolve())
                if resolved not in seen_paths and item.is_file():
                    seen_paths.add(resolved)
                    found.append({"name": item.name, "path": resolved})
        except OSError:
            continue
    return found


def suggest_kali_vm(vms: list[dict]) -> dict | None:
    """Pick selected Kali VM, or auto-suggest a VM matching 'kali', or first accessible VM."""
    selected = next((v for v in vms if v.get("is_kali_selected")), None)
    if selected:
        return selected
    accessible = [v for v in vms if v.get("name") != "<inaccessible>"]
    kali_named = next((v for v in accessible if "kali" in v.get("name", "").lower()), None)
    return kali_named or (accessible[0] if accessible else None)


def _infer_vm_ip_hint(vm: dict | None, active_probe: bool = False) -> str | None:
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
        ip_from_arp = _lookup_ip_by_mac_arp(nic.get("mac"), active_probe=active_probe)
        if ip_from_arp:
            return ip_from_arp
    return None


def _is_tcp_port_open(host: str, port: int, timeout: float = 1.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _enable_ssh_via_guestcontrol(
    db: Session,
    vbox_uuid: str,
    username: str,
    password: str,
) -> bool:
    """Use VirtualBox Guest Additions to enable & start OpenSSH inside Kali without manual terminal access."""
    vboxmanage = find_vboxmanage()
    if vboxmanage is None:
        return False

    tmp_pw_file: str | None = None
    try:
        fd, tmp_pw_file = tempfile.mkstemp(prefix="htb_gc_", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(password)

        cmd = [
            str(vboxmanage),
            "guestcontrol",
            vbox_uuid,
            "run",
            "--exe",
            "/bin/sh",
            "--username",
            username,
            "--passwordfile",
            tmp_pw_file,
            "--wait-stdout",
            "--wait-stderr",
            "--",
            "sh",
            "-c",
            "sudo -S systemctl enable --now ssh",
        ]
        proc = subprocess.run(
            cmd,
            input=password + "\n",
            capture_output=True,
            text=True,
            timeout=20,
            shell=False,
        )
        if proc.returncode == 0:
            record_audit_log(
                db,
                actor="operator",
                action="kali_ssh_started_via_guestcontrol",
                resource_type="virtual_machine",
                resource_id=vbox_uuid,
                details="Enabled and started SSH inside Kali via VirtualBox Guest Additions.",
            )
            return True
        return False
    except (subprocess.SubprocessError, OSError):
        return False
    finally:
        if tmp_pw_file and os.path.exists(tmp_pw_file):
            try:
                os.remove(tmp_pw_file)
            except OSError:
                pass


def _ensure_kali_openvpn_sudoers(db: Session, ssh_password: str | None) -> str | None:
    """Verify openvpn is available and passwordless sudo is configured on Kali (non-destructive)."""
    client, _ = open_ssh_client(db, timeout=8.0)
    try:
        _sin, sout, _serr = client.exec_command(
            "sudo -n /usr/sbin/openvpn --version >/dev/null 2>&1 && echo OK || echo NEED_SUDO",
            timeout=6,
        )
        status_line = sout.read().decode("utf-8", errors="ignore").strip()
        if "OK" in status_line:
            return "OpenVPN sudoers already ready."
        if not ssh_password:
            raise PermissionError(
                "Passwordless sudo for OpenVPN is not yet configured on Kali. Enter your Kali password once above and click CONNECT ALL."
            )

        # Configure scoped sudoers with absolute paths (never shell builtin 'kill') and validate with visudo
        setup_cmd = (
            "sudo -S -p '' sh -c '"
            "TARGET_USER=${SUDO_USER:-$USER}; "
            "OVPN=$(PATH=/usr/sbin:/sbin:/usr/bin:/bin command -v openvpn || echo /usr/sbin/openvpn); "
            "KILLB=/usr/bin/kill; [ ! -x \"$KILLB\" ] && [ -x /bin/kill ] && KILLB=/bin/kill; "
            "echo \"$TARGET_USER ALL=(root) NOPASSWD: $OVPN, $KILLB\" > /etc/sudoers.d/htb-connect-openvpn && "
            "chmod 440 /etc/sudoers.d/htb-connect-openvpn && "
            "visudo -cf /etc/sudoers.d/htb-connect-openvpn'"
        )
        sin, sout, serr = client.exec_command(setup_cmd, timeout=10)
        sin.write(ssh_password + "\n")
        sin.flush()
        rc = sout.channel.recv_exit_status()
        if rc == 0:
            record_audit_log(
                db,
                actor="operator",
                action="kali_sudoers_configured",
                resource_type="device",
                details="Configured scoped passwordless sudo for /usr/sbin/openvpn and kill on Kali.",
            )
            return "Configured scoped OpenVPN sudo access on Kali."
        err_txt = serr.read().decode("utf-8", errors="ignore").strip()
        raise PermissionError(
            f"Could not configure OpenVPN sudoers on Kali ({err_txt or 'check Kali password'})."
        )
    finally:
        client.close()


def get_quickstart_state(db: Session, probe_network: bool = False) -> dict:
    """Aggregate VM, auto-discovered IP, local Windows .ovpn files, SSH, and VPN state."""
    vms = get_detailed_vms(db)
    suggested_vm = suggest_kali_vm(vms)
    conn = get_kali_connection_info(db)
    profiles = list_vpn_profiles(db)
    windows_ovpn = discover_windows_ovpn_files()
    targets = list_targets(db)

    vpn_status = None
    vpn_sudo_ready = True
    if conn.get("agent_status") == "connected":
        try:
            vpn_status = get_vpn_status(db)
            client, _ = open_ssh_client(db, timeout=4.0)
            try:
                _s, sout, _e = client.exec_command(
                    "sudo -n /usr/sbin/openvpn --version >/dev/null 2>&1 && echo OK || echo NEED_SUDO",
                    timeout=4,
                )
                vpn_sudo_ready = "OK" in sout.read().decode("utf-8", errors="ignore")
            finally:
                client.close()
        except Exception:
            vpn_status = None

    ip_hint = conn.get("ssh_host") or _infer_vm_ip_hint(suggested_vm, active_probe=probe_network)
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
                "ip_hint": _infer_vm_ip_hint(v, active_probe=False),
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
        "windows_ovpn_files": windows_ovpn,
        "vpn_status": vpn_status,
        "vpn_sudo_ready": vpn_sudo_ready,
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
    windows_ovpn_path: str | None = None,
) -> dict:
    """One-button connect pipeline: VM -> Auto IP Discovery -> SSH Key -> Agent -> Windows .ovpn -> Kali tun0."""
    steps: list[dict] = []

    # 1. Detect & select Kali VM
    vms = get_detailed_vms(db)
    chosen = (
        next((v for v in vms if v["vbox_uuid"] == vbox_uuid), None)
        if vbox_uuid
        else suggest_kali_vm(vms)
    )
    if chosen is None:
        raise ValueError("No VirtualBox VM found. Create or register your Kali VM in VirtualBox first.")

    vm_record = select_kali_vm(db, chosen["vbox_uuid"])
    steps.append({"step": "select_vm", "ok": True, "detail": f"VM selected: {vm_record.name}"})

    # 2. Start VM if stopped
    if chosen["state"] != "running":
        start_res = start_vm(db, vm_record.vbox_uuid, mode="gui")
        steps.append({"step": "start_vm", "ok": True, "detail": start_res["message"]})
    else:
        steps.append({"step": "start_vm", "ok": True, "detail": "Kali VM is running."})

    # 3. Auto-discover Kali IP (saved/guestproperty -> NAT -> MAC ARP subnet probe)
    resolved_host = (
        (ssh_host or "").strip()
        or vm_record.guest_ip
        or _infer_vm_ip_hint(chosen, active_probe=True)
    )
    if not resolved_host:
        raise ValueError(
            "Could not auto-detect Kali IP. Ensure Kali is booted and SSH is enabled (`sudo systemctl enable --now ssh`), or enter Kali's IP once."
        )

    steps.append({"step": "discover_ip", "ok": True, "detail": f"Kali IP ready: {resolved_host}"})

    ensure_ed25519_keypair()
    clean_user = (ssh_username or "kali").strip()
    save_kali_connection_info(
        db,
        ssh_host=resolved_host,
        ssh_port=ssh_port,
        ssh_username=clean_user,
    )

    # 3b. If SSH port is closed on Kali, try starting SSH automatically via VirtualBox Guest Additions
    if not _is_tcp_port_open(resolved_host, ssh_port):
        if ssh_password and ssh_password.strip():
            started_ssh = _enable_ssh_via_guestcontrol(
                db, vm_record.vbox_uuid, clean_user, ssh_password
            )
            if started_ssh:
                for _ in range(8):
                    if _is_tcp_port_open(resolved_host, ssh_port, timeout=1.0):
                        break
                    time.sleep(0.5)
                steps.append(
                    {
                        "step": "start_kali_ssh",
                        "ok": True,
                        "detail": "Automatically enabled & started OpenSSH inside Kali via Guest Additions.",
                    }
                )

    # 4. Install Ed25519 key if one-time password provided, or verify existing key
    if ssh_password and ssh_password.strip():
        try:
            bootstrap_ssh_key_with_password(db, ssh_password)
            steps.append(
                {
                    "step": "install_ssh_key",
                    "ok": True,
                    "detail": "Installed Ed25519 key into Kali ~/.ssh/authorized_keys.",
                }
            )
        except Exception as exc:
            if not _is_tcp_port_open(resolved_host, ssh_port):
                raise ValueError(
                    f"SSH port {ssh_port} is still closed on {resolved_host}. Verify your Kali password or run `sudo systemctl enable --now ssh` inside Kali."
                ) from exc
            raise

    try:
        ssh_res = test_ssh_connection(db)
    except paramiko.AuthenticationException as exc:
        raise ValueError(
            f"SSH authentication failed for {clean_user}@{resolved_host}. Enter your Kali password once below to pair automatically."
        ) from exc
    except Exception as exc:
        raise ValueError(
            f"SSH is stopped on {resolved_host}:{ssh_port}. Enter your 1st-time Kali password below so HTB Connect can auto-start SSH, or run `sudo systemctl enable --now ssh` inside Kali."
        ) from exc

    steps.append(
        {
            "step": "test_ssh",
            "ok": True,
            "detail": f"SSH connected ({ssh_res['remote_identity']})",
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

    # 6. Auto-pick & import Windows .ovpn if requested or found in Downloads
    target_profile = ovpn_profile_name
    if ovpn_content and ovpn_content.strip():
        meta = import_ovpn_profile(db, ovpn_profile_name or "htb_lab.ovpn", ovpn_content)
        target_profile = meta["name"]
        steps.append({"step": "import_vpn", "ok": True, "detail": f"Encrypted & imported {meta['name']}"})
    elif windows_ovpn_path:
        ovpn_file = Path(windows_ovpn_path)
        if not ovpn_file.is_file() or ovpn_file.suffix.lower() != ".ovpn":
            raise ValueError(f"Selected .ovpn file not found: {windows_ovpn_path}")
        meta = import_ovpn_profile(db, ovpn_file.name, ovpn_file.read_text(encoding="utf-8", errors="ignore"))
        target_profile = meta["name"]
        steps.append({"step": "import_vpn", "ok": True, "detail": f"Imported {meta['name']} from Windows"})
    elif not target_profile:
        existing_profiles = list_vpn_profiles(db)
        if existing_profiles:
            target_profile = existing_profiles[0]["name"]
        else:
            win_ovpns = discover_windows_ovpn_files()
            if win_ovpns:
                auto_file = Path(win_ovpns[0]["path"])
                meta = import_ovpn_profile(
                    db, auto_file.name, auto_file.read_text(encoding="utf-8", errors="ignore")
                )
                target_profile = meta["name"]
                steps.append(
                    {
                        "step": "import_vpn",
                        "ok": True,
                        "detail": f"Auto-imported {meta['name']} from Windows Downloads",
                    }
                )

    vpn_res = None
    if target_profile:
        sudo_note = _ensure_kali_openvpn_sudoers(db, ssh_password)
        if sudo_note:
            steps.append({"step": "prepare_vpn", "ok": True, "detail": sudo_note})

        vpn_res = connect_vpn(db, target_profile)
        steps.append(
            {
                "step": "connect_vpn",
                "ok": vpn_res.get("status") == "connected",
                "detail": vpn_res.get("error_message")
                or f"HTB VPN {vpn_res.get('status')} (tun0 IP: {vpn_res.get('vpn_ip') or 'pending'})",
            }
        )
    else:
        steps.append(
            {
                "step": "connect_vpn",
                "ok": False,
                "detail": "No .ovpn file found in Windows Downloads/Desktop/Documents. Choose your HTB .ovpn file.",
            }
        )

    return {
        "connected": True,
        "kali_ip": resolved_host,
        "vm_name": vm_record.name,
        "vpn_status": vpn_res,
        "steps": steps,
    }
