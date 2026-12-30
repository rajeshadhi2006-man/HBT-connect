"""Encrypted .ovpn storage and OpenVPN session management inside Kali Linux."""

import hashlib
import json
import os
import posixpath
import re
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import KEYS_DIR, VPN_PROFILES_DIR
from app.core.security import generate_ephemeral_key, redact_sensitive_text
from app.models.core_models import ApplicationSetting, VirtualMachine
from app.models.network_models import VpnSession
from app.services.audit_service import record_audit_log
from app.services.ssh_service import (
    KALI_AGENT_REMOTE_ROOT,
    _sftp_mkdir_p,
    exec_kali_agent,
    get_selected_kali_vm,
    open_ssh_client,
)

VAULT_KEY_PATH = KEYS_DIR / "vpn_vault.key"
_SAFE_PROFILE_NAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{1,64}$")
_REMOTE_LINE_RE = re.compile(r"^\s*remote\s+([^\s]+)(?:\s+(\d+))?", re.MULTILINE)
_UNSAFE_OVPN_DIRECTIVE_RE = re.compile(
    r"^\s*(up|down|route-up|route-pre-down|ipchange|tls-verify|client-connect|client-disconnect|learn-address|auth-user-pass-verify)\b",
    re.IGNORECASE | re.MULTILINE,
)


def _get_vault_fernet() -> Fernet:
    """Load or initialize local Fernet key for encrypting stored .ovpn files."""
    VAULT_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not VAULT_KEY_PATH.is_file():
        key = generate_ephemeral_key()
        VAULT_KEY_PATH.write_bytes(key)
        if os.name != "nt":
            os.chmod(VAULT_KEY_PATH, 0o600)
    else:
        key = VAULT_KEY_PATH.read_bytes().strip()
    return Fernet(key)


def normalize_profile_name(raw_name: str) -> str:
    """Normalize and validate profile filename ending in .ovpn."""
    base = Path(raw_name.strip()).name
    if not base.lower().endswith(".ovpn"):
        base = f"{base}.ovpn"
    if not _SAFE_PROFILE_NAME_RE.match(base):
        raise ValueError("Profile name may only contain letters, numbers, '.', '_', and '-'.")
    return base


def validate_ovpn_content(content: str) -> str | None:
    """Validate OpenVPN client config and return parsed remote endpoint (without exposing secrets)."""
    if len(content.strip()) < 20:
        raise ValueError("OpenVPN configuration is empty or too short.")
    if "client" not in content and "dev tun" not in content:
        raise ValueError("Invalid OpenVPN config: missing 'client' or 'dev tun' directive.")
    unsafe = _UNSAFE_OVPN_DIRECTIVE_RE.search(content)
    if unsafe:
        raise ValueError(
            f"Blocked unsafe OpenVPN script-hook directive '{unsafe.group(1)}' for security."
        )
    match = _REMOTE_LINE_RE.search(content)
    if not match:
        raise ValueError("Invalid OpenVPN config: missing 'remote <host>' directive.")
    host = match.group(1)
    port = match.group(2) or "1194"
    return f"{host}:{port}"


def import_ovpn_profile(db: Session, name: str, content: str) -> dict:
    """Validate, encrypt, and persist an HTB .ovpn configuration without exposing secrets."""
    safe_name = normalize_profile_name(name)
    remote_endpoint = validate_ovpn_content(content)

    VPN_PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    enc_path = VPN_PROFILES_DIR / f"{safe_name}.enc"
    fernet = _get_vault_fernet()
    enc_path.write_bytes(fernet.encrypt(content.encode("utf-8")))

    meta = {
        "name": safe_name,
        "remote_endpoint": remote_endpoint,
        "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest()[:16],
        "imported_at": datetime.now(timezone.utc).isoformat(),
    }
    setting_key = f"vpn.profile.{safe_name}"
    existing = db.scalar(select(ApplicationSetting).where(ApplicationSetting.key == setting_key))
    if existing is None:
        db.add(
            ApplicationSetting(
                key=setting_key,
                value=json.dumps(meta),
                value_type="json",
                is_encrypted=False,
                description=f"Imported HTB OpenVPN profile metadata ({safe_name})",
            )
        )
    else:
        existing.value = json.dumps(meta)
    db.commit()

    record_audit_log(
        db,
        actor="operator",
        action="vpn_profile_imported",
        resource_type="vpn_profile",
        resource_id=safe_name,
        details=f"Imported encrypted .ovpn profile {safe_name} (remote {remote_endpoint})",
    )
    return meta


def list_vpn_profiles(db: Session) -> list[dict]:
    """Return metadata for imported .ovpn profiles (never returns keys or certificates)."""
    rows = db.scalars(
        select(ApplicationSetting)
        .where(ApplicationSetting.key.like("vpn.profile.%"))
        .order_by(ApplicationSetting.updated_at.desc())
    ).all()
    profiles = []
    for row in rows:
        try:
            meta = json.loads(row.value)
            enc_file = VPN_PROFILES_DIR / f"{meta['name']}.enc"
            if enc_file.is_file():
                profiles.append(meta)
        except (json.JSONDecodeError, KeyError):
            continue
    return profiles


def delete_vpn_profile(db: Session, profile_name: str) -> dict:
    """Remove an imported encrypted .ovpn profile."""
    safe_name = normalize_profile_name(profile_name)
    enc_file = VPN_PROFILES_DIR / f"{safe_name}.enc"
    if enc_file.is_file():
        enc_file.unlink()
    row = db.scalar(select(ApplicationSetting).where(ApplicationSetting.key == f"vpn.profile.{safe_name}"))
    if row:
        db.delete(row)
        db.commit()
    record_audit_log(
        db,
        actor="operator",
        action="vpn_profile_deleted",
        resource_type="vpn_profile",
        resource_id=safe_name,
        details=f"Deleted .ovpn profile {safe_name}",
    )
    return {"deleted": True, "name": safe_name}


def _decrypt_profile(profile_name: str) -> tuple[str, str]:
    safe_name = normalize_profile_name(profile_name)
    enc_file = VPN_PROFILES_DIR / f"{safe_name}.enc"
    if not enc_file.is_file():
        raise FileNotFoundError(f"VPN profile '{safe_name}' was not found.")
    plaintext = _get_vault_fernet().decrypt(enc_file.read_bytes()).decode("utf-8")
    return safe_name, plaintext


def _require_selected_vm(db: Session) -> VirtualMachine:
    vm = get_selected_kali_vm(db)
    if vm is None:
        raise ValueError("No Kali Linux VM is selected. Select your Kali VM in Virtual Machine Manager first.")
    return vm


def _record_session_state(
    db: Session,
    *,
    vm: VirtualMachine,
    profile_name: str,
    remote_endpoint: str | None,
    kali_vpn_status: dict,
) -> VpnSession:
    latest = db.scalar(
        select(VpnSession)
        .where(VpnSession.vm_id == vm.id)
        .order_by(VpnSession.id.desc())
        .limit(1)
    )
    state = kali_vpn_status.get("status", "disconnected")
    now = datetime.now(timezone.utc)

    if latest is None or latest.status == "disconnected" or latest.profile_name != profile_name:
        latest = VpnSession(
            vm_id=vm.id,
            profile_name=profile_name,
            remote_endpoint=remote_endpoint,
            status=state,
            vpn_ip=kali_vpn_status.get("vpn_ip"),
            pid=kali_vpn_status.get("pid"),
            error_message=kali_vpn_status.get("error_message"),
            connected_at=now if state == "connected" else None,
        )
        db.add(latest)
    else:
        latest.status = state
        latest.vpn_ip = kali_vpn_status.get("vpn_ip")
        latest.pid = kali_vpn_status.get("pid")
        latest.error_message = kali_vpn_status.get("error_message")
        if state == "connected" and latest.connected_at is None:
            latest.connected_at = now
        if state == "disconnected":
            latest.disconnected_at = now
    db.commit()
    db.refresh(latest)
    return latest


def connect_vpn(db: Session, profile_name: str) -> dict:
    """Upload decrypted .ovpn securely over SFTP and start OpenVPN inside Kali."""
    vm = _require_selected_vm(db)
    safe_name, ovpn_text = _decrypt_profile(profile_name)
    remote_endpoint = validate_ovpn_content(ovpn_text)

    client, _device = open_ssh_client(db, timeout=10.0)
    try:
        sftp = client.open_sftp()
        try:
            remote_dir = posixpath.join(KALI_AGENT_REMOTE_ROOT, "ovpn")
            _sftp_mkdir_p(sftp, remote_dir)
            remote_path = posixpath.join(remote_dir, safe_name)
            with sftp.open(remote_path, "w") as remote_file:
                remote_file.write(ovpn_text)
            sftp.chmod(remote_path, 0o600)
        finally:
            sftp.close()
    finally:
        client.close()

    try:
        kali_vpn, _ = exec_kali_agent(
            db, ["vpn-connect", "--profile", safe_name, "--wait", "10"], timeout=20
        )
    except Exception as exc:
        err_text = redact_sensitive_text(str(exc))
        _record_session_state(
            db,
            vm=vm,
            profile_name=safe_name,
            remote_endpoint=remote_endpoint,
            kali_vpn_status={"status": "error", "error_message": err_text},
        )
        record_audit_log(
            db,
            actor="operator",
            action="vpn_connect_failed",
            resource_type="vpn_session",
            resource_id=safe_name,
            status="error",
            details=err_text,
        )
        raise

    session = _record_session_state(
        db,
        vm=vm,
        profile_name=safe_name,
        remote_endpoint=remote_endpoint,
        kali_vpn_status=kali_vpn,
    )
    record_audit_log(
        db,
        actor="operator",
        action="vpn_connected" if session.status == "connected" else "vpn_connect_attempted",
        resource_type="vpn_session",
        resource_id=str(session.id),
        status="success" if session.status in {"connected", "connecting"} else "error",
        details=f"Profile {safe_name} -> {session.status} ({session.vpn_ip or 'no ip'})",
    )
    return format_vpn_status_response(session, kali_vpn)


def disconnect_vpn(db: Session) -> dict:
    """Stop OpenVPN inside Kali and update SQLite session state."""
    vm = _require_selected_vm(db)
    kali_vpn, _ = exec_kali_agent(db, ["vpn-disconnect"], timeout=12)
    latest = db.scalar(
        select(VpnSession).where(VpnSession.vm_id == vm.id).order_by(VpnSession.id.desc()).limit(1)
    )
    if latest:
        latest.status = "disconnected"
        latest.vpn_ip = None
        latest.pid = None
        latest.disconnected_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(latest)

    record_audit_log(
        db,
        actor="operator",
        action="vpn_disconnected",
        resource_type="vpn_session",
        resource_id=str(latest.id) if latest else None,
        details="Disconnected OpenVPN on Kali",
    )
    return format_vpn_status_response(latest, kali_vpn)


def get_vpn_status(db: Session) -> dict:
    """Query live Kali OpenVPN / tun0 state and detect dropped VPN connections."""
    vm = _require_selected_vm(db)
    latest = db.scalar(
        select(VpnSession).where(VpnSession.vm_id == vm.id).order_by(VpnSession.id.desc()).limit(1)
    )

    try:
        kali_vpn, _ = exec_kali_agent(db, ["vpn-status"], timeout=10)
    except Exception as exc:
        return format_vpn_status_response(
            latest,
            {
                "status": latest.status if latest else "disconnected",
                "tun0_present": False,
                "tun0_state": "unreachable",
                "vpn_ip": latest.vpn_ip if latest else None,
                "openvpn_running": False,
                "error_message": f"Kali agent unreachable: {redact_sensitive_text(str(exc))}",
            },
        )

    if latest and latest.status == "connected" and kali_vpn.get("status") != "connected":
        # Detect lost VPN connection
        lost_msg = kali_vpn.get("error_message") or "VPN connection lost (tun0 interface down)."
        latest.status = "error"
        latest.vpn_ip = None
        latest.error_message = lost_msg
        db.commit()
        record_audit_log(
            db,
            actor="system",
            action="vpn_connection_lost",
            resource_type="vpn_session",
            resource_id=str(latest.id),
            status="error",
            details=lost_msg,
        )
    elif latest and kali_vpn.get("status") in {"connected", "connecting", "error"}:
        latest.status = kali_vpn["status"]
        latest.vpn_ip = kali_vpn.get("vpn_ip")
        latest.pid = kali_vpn.get("pid")
        latest.error_message = kali_vpn.get("error_message")
        db.commit()

    return format_vpn_status_response(latest, kali_vpn)


def retry_vpn_connection(db: Session) -> dict:
    """Safely retry the most recent VPN profile with cooldown protection."""
    vm = _require_selected_vm(db)
    latest = db.scalar(
        select(VpnSession).where(VpnSession.vm_id == vm.id).order_by(VpnSession.id.desc()).limit(1)
    )
    if latest is None:
        raise ValueError("No previous VPN session found to retry.")

    elapsed = (datetime.now(timezone.utc) - latest.updated_at.replace(tzinfo=timezone.utc)).total_seconds()
    if elapsed < 5:
        raise ValueError("Please wait at least 5 seconds before retrying the VPN connection.")

    return connect_vpn(db, latest.profile_name)


def get_vpn_logs(db: Session, lines: int = 80) -> dict:
    """Fetch OpenVPN log tail from Kali with dual-layer secret redaction."""
    _require_selected_vm(db)
    raw_logs, _ = exec_kali_agent(db, ["vpn-logs", "--lines", str(max(10, min(lines, 200)))], timeout=10)
    scrubbed_lines = [redact_sensitive_text(line) for line in raw_logs.get("lines", [])]
    return {
        "lines": scrubbed_lines,
        "detected_error": raw_logs.get("detected_error"),
    }


def format_vpn_status_response(session: VpnSession | None, kali_vpn: dict) -> dict:
    return {
        "status": kali_vpn.get("status", "disconnected"),
        "profile_name": session.profile_name if session else None,
        "remote_endpoint": session.remote_endpoint if session else None,
        "tun0_present": bool(kali_vpn.get("tun0_present", False)),
        "tun0_state": kali_vpn.get("tun0_state", "not_detected"),
        "vpn_ip": kali_vpn.get("vpn_ip"),
        "openvpn_running": bool(kali_vpn.get("openvpn_running", False)),
        "pid": kali_vpn.get("pid"),
        "error_message": kali_vpn.get("error_message"),
        "connected_at": session.connected_at if session else None,
    }
