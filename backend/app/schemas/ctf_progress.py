"""Pydantic schemas for CTF Workspace, Encrypted Flags, Write-ups, and Daily Progress."""

from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class CtfNoteCreate(BaseModel):
    target_id: int
    section: str = Field(default="Enumeration", min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=128)
    content_markdown: str = ""


class CtfNoteUpdate(BaseModel):
    section: str | None = Field(default=None, min_length=1, max_length=64)
    title: str | None = Field(default=None, min_length=1, max_length=128)
    content_markdown: str | None = None


class CtfNoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    target_id: int
    section: str
    title: str
    content_markdown: str
    created_at: datetime
    updated_at: datetime


class FlagCreateRequest(BaseModel):
    target_id: int
    flag_type: Literal["user", "root", "challenge"]
    flag_value: str = Field(min_length=4, max_length=256)
    is_verified: bool = False


class FlagMaskedOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    target_id: int
    flag_type: str
    masked_preview: str
    is_verified: bool
    captured_at: datetime


class FlagRevealRequest(BaseModel):
    confirm: bool = False


class WriteupSaveRequest(BaseModel):
    target_id: int
    title: str = Field(min_length=1, max_length=160)
    content_markdown: str = ""
    writeup_id: int | None = None


class WriteupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    target_id: int
    title: str
    content_markdown: str
    is_exported: bool
    created_at: datetime
    updated_at: datetime


class DailyProgressUpsertRequest(BaseModel):
    log_date: date
    challenges_completed: int = Field(ge=0, le=100)
    learning_hours: float = Field(ge=0.0, le=24.0)
    easy_count: int = Field(default=0, ge=0, le=100)
    medium_count: int = Field(default=0, ge=0, le=100)
    hard_count: int = Field(default=0, ge=0, le=100)
    notes: str | None = Field(default=None, max_length=4000)
