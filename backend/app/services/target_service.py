"""HTB target management and challenge session tracking."""

import ipaddress
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ctf_models import ChallengeSession, CtfNote, DailyProgress, HtbTarget
from app.services.audit_service import record_audit_log


def _validate_optional_ip(raw_ip: str | None) -> str | None:
    if raw_ip is None:
        return None
    stripped = raw_ip.strip()
    if not stripped:
        return None
    return str(ipaddress.ip_address(stripped))


def list_targets(db: Session) -> list[HtbTarget]:
    """Return all HTB targets ordered by most recently updated."""
    return list(db.scalars(select(HtbTarget).order_by(HtbTarget.updated_at.desc())).all())


def get_target(db: Session, target_id: int) -> HtbTarget:
    target = db.scalar(select(HtbTarget).where(HtbTarget.id == target_id))
    if target is None:
        raise ValueError(f"HTB target #{target_id} was not found.")
    return target


def create_target(
    db: Session,
    *,
    name: str,
    platform: str = "Hack The Box",
    category: str = "Starting Point",
    difficulty: str = "Tier 0",
    operating_system: str | None = None,
    target_ip: str | None = None,
    primary_protocol: str | None = None,
    tags: str | None = None,
) -> HtbTarget:
    """Create a new HTB target without hardcoding target IPs."""
    clean_ip = _validate_optional_ip(target_ip)
    target = HtbTarget(
        name=name.strip(),
        platform=platform.strip(),
        category=category.strip(),
        difficulty=difficulty.strip(),
        operating_system=operating_system.strip() if operating_system else None,
        target_ip=clean_ip,
        primary_protocol=primary_protocol.strip() if primary_protocol else None,
        tags=tags.strip() if tags else None,
        status="not_started",
    )
    db.add(target)
    db.commit()
    db.refresh(target)

    record_audit_log(
        db,
        actor="operator",
        action="htb_target_created",
        resource_type="htb_target",
        resource_id=str(target.id),
        details=f"Added HTB target '{target.name}' ({target.category} / {target.difficulty})",
    )
    return target


def update_target(
    db: Session,
    target_id: int,
    *,
    name: str | None = None,
    category: str | None = None,
    difficulty: str | None = None,
    operating_system: str | None = None,
    target_ip: str | None = None,
    primary_protocol: str | None = None,
    status: str | None = None,
    tags: str | None = None,
    discovered_services: str | None = None,
) -> HtbTarget:
    """Update HTB target metadata, IP, discovered services, or completion state."""
    target = get_target(db, target_id)
    prev_status = target.status

    if name is not None:
        target.name = name.strip()
    if category is not None:
        target.category = category.strip()
    if difficulty is not None:
        target.difficulty = difficulty.strip()
    if operating_system is not None:
        target.operating_system = operating_system.strip() or None
    if target_ip is not None:
        target.target_ip = _validate_optional_ip(target_ip)
    if primary_protocol is not None:
        target.primary_protocol = primary_protocol.strip() or None
    if tags is not None:
        target.tags = tags.strip() or None
    if discovered_services is not None:
        target.discovered_services = discovered_services
    if status is not None:
        if status not in {"not_started", "in_progress", "completed"}:
            raise ValueError("Status must be not_started, in_progress, or completed.")
        target.status = status
        if status == "completed" and target.completed_at is None:
            target.completed_at = datetime.now(timezone.utc)
            _increment_daily_completion(db, target.difficulty)
        elif status != "completed" and prev_status == "completed":
            target.completed_at = None

    db.commit()
    db.refresh(target)

    record_audit_log(
        db,
        actor="operator",
        action="htb_target_updated",
        resource_type="htb_target",
        resource_id=str(target.id),
        details=f"Updated '{target.name}' (status={target.status}, ip={target.target_ip or 'unset'})",
    )
    return target


def delete_target(db: Session, target_id: int) -> dict:
    """Delete an HTB target and its cascading records."""
    target = get_target(db, target_id)
    name = target.name
    db.delete(target)
    db.commit()
    record_audit_log(
        db,
        actor="operator",
        action="htb_target_deleted",
        resource_type="htb_target",
        resource_id=str(target_id),
        details=f"Deleted HTB target '{name}'",
    )
    return {"deleted": True, "id": target_id, "name": name}


def seed_dancing_starter(db: Session) -> HtbTarget:
    """Create the Dancing Starting Point starter target without hardcoding an IP."""
    existing = db.scalar(select(HtbTarget).where(HtbTarget.name == "Dancing"))
    if existing is not None:
        return existing
    target = create_target(
        db,
        name="Dancing",
        platform="Hack The Box",
        category="Starting Point",
        difficulty="Tier 0",
        operating_system="Windows",
        target_ip=None,
        primary_protocol="SMB",
        tags="starting-point,tier-0,smb",
    )
    db.add(
        CtfNote(
            target_id=target.id,
            section="Enumeration",
            title="Initial Checklist",
            content_markdown="1. Connect HTB Starting Point VPN.\n2. Spawn Dancing and set Target IP.\n3. Run `nmap -sC -sV <TARGET_IP>` and `smbclient -L //<TARGET_IP> -N`.",
        )
    )
    db.commit()
    return target


def _increment_daily_completion(db: Session, difficulty: str) -> None:
    today = date.today()
    row = db.scalar(select(DailyProgress).where(DailyProgress.log_date == today))
    if row is None:
        row = DailyProgress(log_date=today, challenges_completed=0, easy_count=0, medium_count=0, hard_count=0)
        db.add(row)
    row.challenges_completed += 1
    diff_lower = difficulty.lower()
    if "medium" in diff_lower or "tier 1" in diff_lower:
        row.medium_count += 1
    elif "hard" in diff_lower or "insane" in diff_lower or "tier 2" in diff_lower:
        row.hard_count += 1
    else:
        row.easy_count += 1


def start_challenge_session(db: Session, target_id: int) -> ChallengeSession:
    """Start tracking an active HTB challenge session (stops any previously active session)."""
    target = get_target(db, target_id)
    now = datetime.now(timezone.utc)

    active_sessions = db.scalars(
        select(ChallengeSession).where(ChallengeSession.status == "active")
    ).all()
    for prev in active_sessions:
        started = prev.started_at.replace(tzinfo=timezone.utc) if prev.started_at.tzinfo is None else prev.started_at
        prev.status = "stopped"
        prev.ended_at = now
        prev.duration_seconds = max(0, int((now - started).total_seconds()))

    session = ChallengeSession(target_id=target.id, status="active", started_at=now)
    db.add(session)
    if target.status == "not_started":
        target.status = "in_progress"
    db.commit()
    db.refresh(session)

    record_audit_log(
        db,
        actor="operator",
        action="challenge_session_started",
        resource_type="challenge_session",
        resource_id=str(session.id),
        details=f"Started session for {target.name}",
    )
    return session


def stop_challenge_session(db: Session, session_id: int, summary: str | None = None) -> ChallengeSession:
    """Stop an active challenge session and accumulate learning hours for today."""
    session = db.scalar(select(ChallengeSession).where(ChallengeSession.id == session_id))
    if session is None:
        raise ValueError(f"Challenge session #{session_id} not found.")
    if session.status != "active":
        return session

    now = datetime.now(timezone.utc)
    started = session.started_at.replace(tzinfo=timezone.utc) if session.started_at.tzinfo is None else session.started_at
    elapsed = max(0, int((now - started).total_seconds()))

    session.status = "stopped"
    session.ended_at = now
    session.duration_seconds = elapsed
    if summary:
        session.summary = summary.strip()

    today = date.today()
    dp = db.scalar(select(DailyProgress).where(DailyProgress.log_date == today))
    if dp is None:
        dp = DailyProgress(log_date=today, learning_hours=0.0)
        db.add(dp)
    dp.learning_hours = round(dp.learning_hours + (elapsed / 3600.0), 2)

    db.commit()
    db.refresh(session)

    record_audit_log(
        db,
        actor="operator",
        action="challenge_session_stopped",
        resource_type="challenge_session",
        resource_id=str(session.id),
        details=f"Stopped session #{session.id} ({elapsed}s)",
    )
    return session


def list_target_sessions(db: Session, target_id: int | None = None) -> list[ChallengeSession]:
    stmt = select(ChallengeSession).order_by(ChallengeSession.id.desc())
    if target_id is not None:
        stmt = stmt.where(ChallengeSession.target_id == target_id)
    return list(db.scalars(stmt.limit(50)).all())
