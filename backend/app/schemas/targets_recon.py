"""Pydantic schemas for HTB Targets, Challenge Sessions, Recon, and Terminal History."""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class HtbTargetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    platform: str = Field(default="Hack The Box", max_length=64)
    category: str = Field(default="Starting Point", max_length=64)
    difficulty: str = Field(default="Tier 0", max_length=32)
    operating_system: str | None = Field(default=None, max_length=64)
    target_ip: str | None = Field(default=None, max_length=64)
    primary_protocol: str | None = Field(default=None, max_length=64)
    tags: str | None = Field(default=None, max_length=255)


class HtbTargetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    category: str | None = Field(default=None, max_length=64)
    difficulty: str | None = Field(default=None, max_length=32)
    operating_system: str | None = Field(default=None, max_length=64)
    target_ip: str | None = Field(default=None, max_length=64)
    primary_protocol: str | None = Field(default=None, max_length=64)
    status: Literal["not_started", "in_progress", "completed"] | None = None
    tags: str | None = Field(default=None, max_length=255)
    discovered_services: str | None = None


class HtbTargetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    platform: str
    category: str
    difficulty: str
    operating_system: str | None = None
    target_ip: str | None = None
    primary_protocol: str | None = None
    status: str
    tags: str | None = None
    discovered_services: str | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ChallengeSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    target_id: int
    status: str
    started_at: datetime
    ended_at: datetime | None = None
    duration_seconds: int
    summary: str | None = None


class StopSessionRequest(BaseModel):
    summary: str | None = Field(default=None, max_length=2000)


class ReconProfileInfo(BaseModel):
    id: str
    tool: str
    label: str


class ReconPreviewRequest(BaseModel):
    target_id: int
    profile: str
    ports: str | None = Field(default=None, max_length=64)


class ReconExecuteRequest(BaseModel):
    target_id: int
    profile: str
    ports: str | None = Field(default=None, max_length=64)
    timeout_seconds: int = Field(default=120, ge=10, le=300)
    confirm: bool = False


class ScanHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    target_id: int
    tool_name: str
    command_executed: str
    target_ip: str
    status: str
    exit_code: int | None = None
    output_text: str | None = None
    duration_ms: int | None = None
    created_at: datetime


class CommandHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    target_id: int | None = None
    session_id: str | None = None
    command: str
    executed_on: str
    exit_code: int | None = None
    created_at: datetime
