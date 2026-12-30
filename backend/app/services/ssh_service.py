"""Authenticated SSH and SFTP orchestration for the selected Kali Linux VM."""

import hashlib
import json
import os
import posixpath
from datetime import datetime, timezone
from pathlib import Path

import paramiko
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import KALI_AGENT_DIR, KEYS_DIR
from app.models.core_models import ApplicationSetting, Device, VirtualMachine
from app.services.audit_service import record_audit_log

DEFAULT_KEY_PATH = KEYS_DIR / "htb_connect_ed25519"
KALI_AGENT_LOCAL_DIR = KALI_AGENT_DIR
KALI_AGENT_REMOTE_ROOT = ".htb-connect-agent"
_LAST_KALI_TELEMETRY: dict | None = None


def get_cached_kali_telemetry() -> dict | None:
    """Return the most recent telemetry snapshot received from the Kali agent."""
    return _LAST_KALI_TELEMETRY


class TofuHostKeyPolicy(paramiko.MissingHostKeyPolicy):
    """Trust-On-First-Use host key policy bound to the registered Kali Device fingerprint."""

    def __init__(self, expected_fingerprint: str | None):
        self.expected_fingerprint = expected_fingerprint
        self.observed_fingerprint: str | None = None

    def missing_host_key(self, client, hostname, key) -> None:
        digest = hashlib.sha256(key.asbytes()).hexdigest()
        self.observed_fingerprint = f"SHA256:{digest}"
        if self.expected_fingerprint and self.expected_fingerprint != self.observed_fingerprint:
            raise paramiko.SSHException(
                f"SSH host key mismatch for {hostname}: expected {self.expected_fingerprint}, got {self.observed_fingerprint}"
            )


def ensure_ed25519_keypair(overwrite: bool = False) -> tuple[Path, str]:
    """Generate or load local Ed25519 SSH keypair; never returns the private key content."""
    KEYS_DIR.mkdir(parents=True, exist_ok=True)
    pub_path = Path(f"{DEFAULT_KEY_PATH}.pub")

    if overwrite or not DEFAULT_KEY_PATH.is_file() or not pub_path.is_file():
        private_key = ed25519.Ed25519PrivateKey.generate()
        private_bytes = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.OpenSSH,
            encryption_algorithm=serialization.NoEncryption(),
        )
        DEFAULT_KEY_PATH.write_bytes(private_bytes)
        if os.name != "nt":
            os.chmod(DEFAULT_KEY_PATH, 0o600)

        pub_text = (
            private_key.public_key()
            .public_bytes(
                encoding=serialization.Encoding.OpenSSH,
                format=serialization.PublicFormat.OpenSSH,
            )
            .decode("utf-8")
            + " htb-connect-windows"
        )
        pub_path.write_text(pub_text + "\n", encoding="utf-8")

    return DEFAULT_KEY_PATH, pub_path.read_text(encoding="utf-8").strip()


def get_setting_value(db: Session, key: str, default: str | None = None) -> str | None:
    row = db.scalar(select(ApplicationSetting).where(ApplicationSetting.key == key))
    return row.value if row else default


def upsert_setting_value(db: Session, key: str, value: str, description: str) -> None:
    row = db.scalar(select(ApplicationSetting).where(ApplicationSetting.key == key))
    if row is None:
        db.add(
            ApplicationSetting(
                key=key,
                value=value,
                value_type="string",
                description=description,
            )
        )
    else:
        row.value = value
    db.commit()


def get_selected_kali_vm(db: Session) -> VirtualMachine | None:
    return db.scalar(select(VirtualMachine).where(VirtualMachine.is_kali_selected.is_(True)))


def get_kali_connection_info(db: Session) -> dict:
    """Return non-secret SSH connection config for the selected Kali VM."""
    vm = get_selected_kali_vm(db)
    device = db.scalar(
        select(Device).where(Device.device_type == "kali_agent").order_by(Device.id.desc()).limit(1)
    )
    key_path = get_setting_value(db, "kali.ssh_key_path")
    pub_key: str | None = None
    if DEFAULT_KEY_PATH.is_file() and Path(f"{DEFAULT_KEY_PATH}.pub").is_file():
        pub_key = Path(f"{DEFAULT_KEY_PATH}.pub").read_text(encoding="utf-8").strip()
        if not key_path:
            key_path = str(DEFAULT_KEY_PATH)

    return {
        "selected_vm_uuid": vm.vbox_uuid if vm else None,
        "selected_vm_name": vm.name if vm else None,
        "ssh_host": (vm.guest_ip if vm else None) or (device.ip_address if device else None),
        "ssh_port": vm.ssh_port if vm else 22,
        "ssh_username": vm.ssh_username if vm else None,
        "ssh_key_path": key_path,
        "public_key": pub_key,
        "host_fingerprint": device.fingerprint if device else None,
        "agent_status": device.status if device else "not_configured",
        "last_seen_at": device.last_seen_at if device else None,
    }


def save_kali_connection_info(
    db: Session,
    *,
    ssh_host: str,
    ssh_port: int,
    ssh_username: str,
    ssh_key_path: str | None = None,
) -> dict:
    """Persist SSH target parameters for the selected Kali VM."""
    vm = get_selected_kali_vm(db)
    if vm is None:
        raise ValueError("Select a Kali VM in Virtual Machine Manager before configuring SSH.")

    resolved_key = ssh_key_path.strip() if ssh_key_path else None
    if not resolved_key:
        default_key, _ = ensure_ed25519_keypair()
        resolved_key = str(default_key)
    elif not Path(resolved_key).is_file():
        raise ValueError(f"SSH private key file does not exist: {resolved_key}")

    vm.guest_ip = ssh_host.strip()
    vm.ssh_port = int(ssh_port)
    vm.ssh_username = ssh_username.strip()

    device = db.scalar(
        select(Device).where(Device.device_type == "kali_agent").order_by(Device.id.desc()).limit(1)
    )
    if device is None:
        device = Device(
            name=vm.name,
            device_type="kali_agent",
            hostname=vm.name,
            ip_address=vm.guest_ip,
            ssh_port=vm.ssh_port,
            status="disconnected",
        )
        db.add(device)
    else:
        device.name = vm.name
        device.ip_address = vm.guest_ip
        device.ssh_port = vm.ssh_port

    db.commit()
    upsert_setting_value(db, "kali.ssh_key_path", resolved_key, "Local SSH private key path for Kali VM")

    record_audit_log(
        db,
        actor="operator",
        action="kali_ssh_configured",
        resource_type="device",
        resource_id=vm.vbox_uuid,
        details=f"Configured SSH endpoint {vm.ssh_username}@{vm.guest_ip}:{vm.ssh_port}",
    )
    return get_kali_connection_info(db)


def _load_private_key(key_path: Path, passphrase: str | None = None) -> paramiko.PKey:
    loaders = (paramiko.Ed25519Key, paramiko.RSAKey, paramiko.ECDSAKey)
    last_err: Exception | None = None
    for loader in loaders:
        try:
            return loader.from_private_key_file(str(key_path), password=passphrase)
        except Exception as exc:
            last_err = exc
    raise ValueError(f"Unable to load SSH private key from {key_path}: {last_err}")


def open_ssh_client(db: Session, timeout: float = 8.0) -> tuple[paramiko.SSHClient, Device]:
    """Open an authenticated Paramiko SSH client to the configured Kali VM."""
    info = get_kali_connection_info(db)
    if not info["ssh_host"] or not info["ssh_username"]:
        raise ValueError("Kali SSH host and username must be configured first.")

    key_path_str = info["ssh_key_path"]
    if not key_path_str or not Path(key_path_str).is_file():
        raise ValueError("SSH private key not found. Generate or specify an SSH key first.")

    pkey = _load_private_key(Path(key_path_str))
    device = db.scalar(
        select(Device).where(Device.device_type == "kali_agent").order_by(Device.id.desc()).limit(1)
    )
    if device is None:
        raise ValueError("Kali agent device record is not initialized.")

    policy = TofuHostKeyPolicy(device.fingerprint)
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(policy)
    client.connect(
        hostname=info["ssh_host"],
        port=int(info["ssh_port"]),
        username=info["ssh_username"],
        pkey=pkey,
        timeout=timeout,
        allow_agent=False,
        look_for_keys=False,
    )

    if policy.observed_fingerprint and not device.fingerprint:
        device.fingerprint = policy.observed_fingerprint
    device.status = "connected"
    device.last_seen_at = datetime.now(timezone.utc)
    db.commit()
    return client, device


def bootstrap_ssh_key_with_password(db: Session, password: str) -> dict:
    """One-time helper: install local Ed25519 public key into Kali ~/.ssh/authorized_keys without storing the password."""
    info = get_kali_connection_info(db)
    if not info["ssh_host"] or not info["ssh_username"]:
        raise ValueError("Configure SSH host and username before installing the SSH key.")

    _, pub_key = ensure_ed25519_keypair()
    device = db.scalar(
        select(Device).where(Device.device_type == "kali_agent").order_by(Device.id.desc()).limit(1)
    )
    policy = TofuHostKeyPolicy(device.fingerprint if device else None)
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(policy)

    try:
        client.connect(
            hostname=info["ssh_host"],
            port=int(info["ssh_port"]),
            username=info["ssh_username"],
            password=password,
            timeout=10.0,
            allow_agent=False,
            look_for_keys=False,
        )
        sftp = client.open_sftp()
        try:
            try:
                sftp.stat(".ssh")
            except FileNotFoundError:
                sftp.mkdir(".ssh", mode=0o700)
            sftp.chmod(".ssh", 0o700)

            auth_path = ".ssh/authorized_keys"
            existing = ""
            try:
                with sftp.open(auth_path, "r") as f:
                    existing = f.read().decode("utf-8", errors="ignore")
            except FileNotFoundError:
                existing = ""

            if pub_key not in existing:
                prefix = "\n" if existing and not existing.endswith("\n") else ""
                with sftp.open(auth_path, "w") as f:
                    f.write(existing + prefix + pub_key + "\n")
            sftp.chmod(auth_path, 0o600)
        finally:
            sftp.close()

        if device and policy.observed_fingerprint and not device.fingerprint:
            device.fingerprint = policy.observed_fingerprint
            db.commit()

        record_audit_log(
            db,
            actor="operator",
            action="kali_ssh_key_installed",
            resource_type="device",
            resource_id=info["selected_vm_uuid"],
            details=f"Installed Ed25519 public key into {info['ssh_username']}@{info['ssh_host']}:~/.ssh/authorized_keys",
        )
        return {"installed": True, "public_key": pub_key, "message": "SSH public key installed into Kali authorized_keys."}
    finally:
        client.close()


def test_ssh_connection(db: Session) -> dict:
    """Verify key-based SSH authentication against the selected Kali VM."""
    client: paramiko.SSHClient | None = None
    try:
        client, device = open_ssh_client(db)
        _stdin, stdout, stderr = client.exec_command("uname -a && id -un", timeout=8)
        out = stdout.read().decode("utf-8", errors="replace").strip()
        err = stderr.read().decode("utf-8", errors="replace").strip()
        exit_code = stdout.channel.recv_exit_status()
        if exit_code != 0:
            raise RuntimeError(err or f"Remote command exited with status {exit_code}")

        record_audit_log(
            db,
            actor="operator",
            action="kali_ssh_tested",
            resource_type="device",
            resource_id=str(device.id),
            details=f"Verified SSH connection to {device.ip_address}",
        )
        return {
            "connected": True,
            "host_fingerprint": device.fingerprint,
            "remote_identity": out,
            "message": "Authenticated SSH connection verified.",
        }
    except Exception as exc:
        device = db.scalar(
            select(Device).where(Device.device_type == "kali_agent").order_by(Device.id.desc()).limit(1)
        )
        if device:
            device.status = "disconnected"
            db.commit()
        record_audit_log(
            db,
            actor="operator",
            action="kali_ssh_test_failed",
            resource_type="device",
            resource_id=str(device.id) if device else None,
            status="error",
            details=str(exc),
        )
        raise
    finally:
        if client is not None:
            client.close()


def _sftp_mkdir_p(sftp: paramiko.SFTPClient, remote_dir: str) -> None:
    parts = [p for p in remote_dir.split("/") if p]
    current = ""
    for part in parts:
        current = f"{current}/{part}" if current else part
        try:
            sftp.stat(current)
        except FileNotFoundError:
            sftp.mkdir(current, mode=0o700)


def deploy_kali_agent(db: Session) -> dict:
    """Upload the Python kali-agent package over SFTP and verify `agent.cli status`."""
    if not KALI_AGENT_LOCAL_DIR.is_dir():
        raise FileNotFoundError(f"Local kali-agent directory missing: {KALI_AGENT_LOCAL_DIR}")

    client, device = open_ssh_client(db, timeout=10.0)
    uploaded_files = 0
    try:
        sftp = client.open_sftp()
        try:
            _sftp_mkdir_p(sftp, KALI_AGENT_REMOTE_ROOT)
            for local_path in KALI_AGENT_LOCAL_DIR.rglob("*.py"):
                rel = local_path.relative_to(KALI_AGENT_LOCAL_DIR.parent).as_posix()
                remote_path = posixpath.join(KALI_AGENT_REMOTE_ROOT, rel)
                remote_parent = posixpath.dirname(remote_path)
                _sftp_mkdir_p(sftp, remote_parent)
                sftp.put(str(local_path), remote_path)
                uploaded_files += 1
        finally:
            sftp.close()

        cmd = f"PYTHONPATH=$HOME/{KALI_AGENT_REMOTE_ROOT} python3 -m agent.cli status"
        _stdin, stdout, stderr = client.exec_command(cmd, timeout=10)
        out = stdout.read().decode("utf-8", errors="replace").strip()
        err = stderr.read().decode("utf-8", errors="replace").strip()
        exit_code = stdout.channel.recv_exit_status()
        if exit_code != 0:
            raise RuntimeError(err or f"Kali agent verification failed with exit code {exit_code}")

        agent_status = json.loads(out)
        global _LAST_KALI_TELEMETRY
        _LAST_KALI_TELEMETRY = agent_status
        record_audit_log(
            db,
            actor="operator",
            action="kali_agent_deployed",
            resource_type="device",
            resource_id=str(device.id),
            details=f"Deployed {uploaded_files} agent files to ~/{KALI_AGENT_REMOTE_ROOT}",
        )
        return {
            "deployed": True,
            "files_uploaded": uploaded_files,
            "remote_path": f"~/{KALI_AGENT_REMOTE_ROOT}",
            "agent_status": agent_status,
        }
    finally:
        client.close()


def fetch_kali_status(db: Session) -> dict:
    """Invoke `agent.cli status` on Kali over SSH and update local DB telemetry."""
    client, device = open_ssh_client(db, timeout=6.0)
    try:
        cmd = f"PYTHONPATH=$HOME/{KALI_AGENT_REMOTE_ROOT} python3 -m agent.cli status"
        _stdin, stdout, stderr = client.exec_command(cmd, timeout=8)
        out = stdout.read().decode("utf-8", errors="replace").strip()
        err = stderr.read().decode("utf-8", errors="replace").strip()
        exit_code = stdout.channel.recv_exit_status()
        if exit_code != 0:
            raise RuntimeError(err or f"Kali agent returned exit code {exit_code}")

        payload = json.loads(out)
        global _LAST_KALI_TELEMETRY
        _LAST_KALI_TELEMETRY = payload
        vm = get_selected_kali_vm(db)
        if vm and payload.get("primary_ip"):
            vm.guest_ip = payload["primary_ip"]
        device.ip_address = payload.get("primary_ip") or device.ip_address
        device.hostname = payload.get("health", {}).get("hostname", device.hostname)
        device.status = "connected"
        device.last_seen_at = datetime.now(timezone.utc)
        db.commit()
        return payload
    finally:
        client.close()


def exec_kali_agent(db: Session, agent_args: list[str], timeout: int = 15) -> tuple[dict, Device]:
    """Execute a kali-agent CLI subcommand over authenticated SSH and parse its JSON response."""
    import shlex

    safe_args = " ".join(shlex.quote(arg) for arg in agent_args)
    client, device = open_ssh_client(db, timeout=min(float(timeout), 10.0))
    try:
        cmd = f"PYTHONPATH=$HOME/{KALI_AGENT_REMOTE_ROOT} python3 -m agent.cli {safe_args}"
        _stdin, stdout, stderr = client.exec_command(cmd, timeout=timeout)
        out = stdout.read().decode("utf-8", errors="replace").strip()
        err = stderr.read().decode("utf-8", errors="replace").strip()
        exit_code = stdout.channel.recv_exit_status()
        if exit_code != 0:
            raise RuntimeError(err or f"Kali agent exited with code {exit_code}")
        return json.loads(out), device
    finally:
        client.close()
