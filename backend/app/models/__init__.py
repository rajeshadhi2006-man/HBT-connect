"""Export all ORM models so SQLAlchemy metadata and Alembic see every table."""

from app.database.session import Base
from app.models.core_models import (
    ApplicationSetting,
    AuditLog,
    Device,
    User,
    VirtualMachine,
)
from app.models.ctf_models import (
    ChallengeSession,
    CommandHistory,
    CtfNote,
    DailyProgress,
    Flag,
    HtbTarget,
    ScanHistory,
    Writeup,
)
from app.models.network_models import NetworkInterface, VpnSession

__all__ = [
    "Base",
    "User",
    "Device",
    "VirtualMachine",
    "VpnSession",
    "NetworkInterface",
    "HtbTarget",
    "ChallengeSession",
    "ScanHistory",
    "CommandHistory",
    "CtfNote",
    "Flag",
    "Writeup",
    "DailyProgress",
    "AuditLog",
    "ApplicationSetting",
]
