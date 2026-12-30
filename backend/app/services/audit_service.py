"""Audit logging helper with sensitive text redaction."""

from sqlalchemy.orm import Session

from app.core.security import redact_sensitive_text
from app.models.core_models import AuditLog


def record_audit_log(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    actor: str = "system",
    status: str = "success",
    details: str | None = None,
) -> AuditLog:
    """Persist an audit log entry with redacted details."""
    safe_details = redact_sensitive_text(details) if details else None
    entry = AuditLog(
        actor=actor,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        status=status,
        details=safe_details,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
