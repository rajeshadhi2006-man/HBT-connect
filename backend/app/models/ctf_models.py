"""HTB targets, sessions, scans, commands, notes, flags, writeups, and daily progress."""

from datetime import date, datetime
from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.base import TimestampMixin, utc_now


class HtbTarget(TimestampMixin, Base):
    """Hack The Box machine/challenge target record."""

    __tablename__ = "htb_targets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(64), default="Hack The Box", nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="Starting Point", nullable=False)
    difficulty: Mapped[str] = mapped_column(String(32), default="Tier 0", nullable=False)
    operating_system: Mapped[str | None] = mapped_column(String(64), nullable=True)
    target_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    primary_protocol: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="not_started", nullable=False)
    tags: Mapped[str | None] = mapped_column(String(255), nullable=True)
    discovered_services: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    sessions: Mapped[list["ChallengeSession"]] = relationship(
        back_populates="target", cascade="all, delete-orphan"
    )
    scans: Mapped[list["ScanHistory"]] = relationship(
        back_populates="target", cascade="all, delete-orphan"
    )
    commands: Mapped[list["CommandHistory"]] = relationship(back_populates="target")
    notes: Mapped[list["CtfNote"]] = relationship(
        back_populates="target", cascade="all, delete-orphan"
    )
    flags: Mapped[list["Flag"]] = relationship(
        back_populates="target", cascade="all, delete-orphan"
    )
    writeups: Mapped[list["Writeup"]] = relationship(
        back_populates="target", cascade="all, delete-orphan"
    )


class ChallengeSession(TimestampMixin, Base):
    """Timed work session against an HTB target."""

    __tablename__ = "challenge_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    target_id: Mapped[int] = mapped_column(ForeignKey("htb_targets.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    target: Mapped["HtbTarget"] = relationship(back_populates="sessions")


class ScanHistory(TimestampMixin, Base):
    """Authorized reconnaissance scans executed inside Kali."""

    __tablename__ = "scan_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    target_id: Mapped[int] = mapped_column(ForeignKey("htb_targets.id", ondelete="CASCADE"), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    command_executed: Mapped[str] = mapped_column(Text, nullable=False)
    target_ip: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    target: Mapped["HtbTarget"] = relationship(back_populates="scans")


class CommandHistory(Base):
    """Command execution history inside Kali terminal or authorized runner."""

    __tablename__ = "command_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    target_id: Mapped[int | None] = mapped_column(ForeignKey("htb_targets.id", ondelete="SET NULL"), nullable=True)
    session_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    command: Mapped[str] = mapped_column(Text, nullable=False)
    executed_on: Mapped[str] = mapped_column(String(32), default="kali", nullable=False)
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_preview: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    target: Mapped["HtbTarget | None"] = relationship(back_populates="commands")


class CtfNote(TimestampMixin, Base):
    """Structured CTF enumeration and finding notes."""

    __tablename__ = "ctf_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    target_id: Mapped[int] = mapped_column(ForeignKey("htb_targets.id", ondelete="CASCADE"), nullable=False)
    section: Mapped[str] = mapped_column(String(64), default="Enumeration", nullable=False)
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    content_markdown: Mapped[str] = mapped_column(Text, default="", nullable=False)

    target: Mapped["HtbTarget"] = relationship(back_populates="notes")


class Flag(TimestampMixin, Base):
    """Encrypted/masked flag storage per HTB target."""

    __tablename__ = "flags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    target_id: Mapped[int] = mapped_column(ForeignKey("htb_targets.id", ondelete="CASCADE"), nullable=False)
    flag_type: Mapped[str] = mapped_column(String(32), nullable=False)  # user | root | challenge
    encrypted_value: Mapped[str] = mapped_column(Text, nullable=False)
    masked_preview: Mapped[str] = mapped_column(String(64), nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    target: Mapped["HtbTarget"] = relationship(back_populates="flags")


class Writeup(TimestampMixin, Base):
    """Markdown write-ups for completed HTB targets."""

    __tablename__ = "writeups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    target_id: Mapped[int] = mapped_column(ForeignKey("htb_targets.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    content_markdown: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_exported: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    target: Mapped["HtbTarget"] = relationship(back_populates="writeups")


class DailyProgress(TimestampMixin, Base):
    """Daily Hack The Box learning log."""

    __tablename__ = "daily_progress"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    log_date: Mapped[date] = mapped_column(Date, unique=True, nullable=False, index=True)
    challenges_completed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    learning_hours: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    easy_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    medium_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    hard_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
