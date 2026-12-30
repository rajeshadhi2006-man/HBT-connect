"""Pydantic schemas for Phase 2 VirtualBox VM management and Kali SSH agent APIs."""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


class NetworkAdapterInfo(BaseModel):
    slot: int
    mode: str
    hardware: str | None = None
    mac: str | None = None
    cable_connected: bool = True
    attachment: str | None = None
    nat_forwards: list[str] = []


class DetailedVirtualMachineInfo(BaseModel):
    vbox_uuid: str
    name: str
    state: str
    os_type: str | None = None
    memory_mb: int | None = None
    cpus: int | None = None
    network_mode: str | None = None
    network_adapters: list[NetworkAdapterInfo] = []
    guest_ips: list[str] = []
    guest_ip: str | None = None
    ssh_port: int = 22
    ssh_username: str | None = None
    is_kali_selected: bool = False


class VmStartRequest(BaseModel):
    mode: Literal["gui", "headless"] = "gui"


class VmConfirmActionRequest(BaseModel):
    confirm: bool = Field(default=False, description="Must be true for destructive or power actions")


class VmActionResponse(BaseModel):
    vbox_uuid: str
    action: str
    state: str
    message: str


class KaliConnectionConfig(BaseModel):
    selected_vm_uuid: str | None = None
    selected_vm_name: str | None = None
    ssh_host: str | None = None
    ssh_port: int = 22
    ssh_username: str | None = None
    ssh_key_path: str | None = None
    public_key: str | None = None
    host_fingerprint: str | None = None
    agent_status: str = "not_configured"
    last_seen_at: datetime | None = None


class KaliConnectionUpdateRequest(BaseModel):
    ssh_host: str = Field(min_length=1, max_length=128)
    ssh_port: int = Field(default=22, ge=1, le=65535)
    ssh_username: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    ssh_key_path: str | None = Field(default=None, max_length=512)


class SshBootstrapKeyRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class SshKeyPairResponse(BaseModel):
    key_path: str
    public_key: str


class SshTestResponse(BaseModel):
    connected: bool
    host_fingerprint: str | None = None
    remote_identity: str
    message: str


class KaliDeployResponse(BaseModel):
    deployed: bool
    files_uploaded: int
    remote_path: str
    agent_status: dict
