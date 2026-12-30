"""Pydantic response and request schemas for Phase 1 APIs."""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str
    version: str
    database_connected: bool
    database_tables: int
    timestamp_utc: datetime


class VirtualBoxSummary(BaseModel):
    installed: bool
    vboxmanage_path: str | None = None
    version: str | None = None
    registered_vms_count: int = 0
    running_vms_count: int = 0
    selected_kali_vm_name: str | None = None
    selected_kali_vm_uuid: str | None = None
    selected_kali_vm_state: str = "not_configured"


class VirtualMachineInfo(BaseModel):
    vbox_uuid: str
    name: str
    state: str
    is_kali_selected: bool = False


class VpnStatusSummary(BaseModel):
    status: Literal["connected", "connecting", "disconnected", "error"] = "disconnected"
    tun0_status: Literal["up", "down", "not_detected"] = "not_detected"
    vpn_ip: str | None = None
    profile_name: str | None = None


class NetworkStatusSummary(BaseModel):
    kali_agent_status: Literal["connected", "disconnected", "not_configured"] = "not_configured"
    kali_ip: str | None = None
    internet_connectivity: bool = False
    target_connectivity: Literal["reachable", "unreachable", "no_target"] = "no_target"


class HostMetrics(BaseModel):
    cpu_percent: float
    ram_percent: float
    ram_used_gb: float
    ram_total_gb: float
    platform: str
    uptime_seconds: int


class TargetProgressSummary(BaseModel):
    active_target_name: str | None = None
    active_target_ip: str | None = None
    active_challenge_category: str | None = None
    daily_challenges_completed: int = 0
    total_challenges_completed: int = 0
    total_targets: int = 0


class AuditLogEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor: str
    action: str
    resource_type: str
    resource_id: str | None = None
    status: str
    details: str | None = None
    created_at: datetime


class DashboardStatusResponse(BaseModel):
    backend_online: bool
    database_connected: bool
    virtualbox: VirtualBoxSummary
    vpn: VpnStatusSummary
    network: NetworkStatusSummary
    host_metrics: HostMetrics
    kali_metrics_available: bool = False
    kali_cpu_percent: float | None = None
    kali_ram_percent: float | None = None
    progress: TargetProgressSummary
    recent_activities: list[AuditLogEntry]
    timestamp_utc: datetime


class SettingItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    value: str
    value_type: str
    description: str | None = None
    updated_at: datetime


class SettingUpdateRequest(BaseModel):
    key: str = Field(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9_.-]+$")
    value: str = Field(max_length=2000)
    value_type: Literal["string", "integer", "boolean", "json"] = "string"
    description: str | None = Field(default=None, max_length=255)
