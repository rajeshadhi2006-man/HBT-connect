"""Pydantic schemas for Phase 3 OpenVPN management and Network Monitor APIs."""

from datetime import datetime
from pydantic import BaseModel, Field


class VpnProfileImportRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    content: str = Field(min_length=20, max_length=100000)


class VpnProfileMeta(BaseModel):
    name: str
    remote_endpoint: str | None = None
    sha256: str
    imported_at: str


class VpnConnectRequest(BaseModel):
    profile_name: str = Field(min_length=1, max_length=80)


class VpnStatusResponse(BaseModel):
    status: str
    profile_name: str | None = None
    remote_endpoint: str | None = None
    tun0_present: bool = False
    tun0_state: str = "not_detected"
    vpn_ip: str | None = None
    openvpn_running: bool = False
    pid: int | None = None
    error_message: str | None = None
    connected_at: datetime | None = None


class VpnLogsResponse(BaseModel):
    lines: list[str]
    detected_error: str | None = None


class PingRequest(BaseModel):
    target_ip: str = Field(min_length=3, max_length=64)
    count: int = Field(default=2, ge=1, le=5)


class PortCheckRequest(BaseModel):
    target_ip: str = Field(min_length=3, max_length=64)
    port: int = Field(ge=1, le=65535)
