"""CTF notes, encrypted flag storage, and Markdown write-up services."""

import os
from pathlib import Path
from cryptography.fernet import Fernet
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import KEYS_DIR
from app.core.security import generate_ephemeral_key
from app.models.ctf_models import CtfNote, Flag, HtbTarget, Writeup
from app.services.audit_service import record_audit_log
from app.services.target_service import get_target

FLAG_VAULT_KEY_PATH = KEYS_DIR / "flag_vault.key"


def _get_flag_fernet() -> Fernet:
    FLAG_VAULT_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not FLAG_VAULT_KEY_PATH.is_file():
        key = generate_ephemeral_key()
        FLAG_VAULT_KEY_PATH.write_bytes(key)
        if os.name != "nt":
            os.chmod(FLAG_VAULT_KEY_PATH, 0o600)
    else:
        key = FLAG_VAULT_KEY_PATH.read_bytes().strip()
    return Fernet(key)


def mask_flag_value(raw_flag: str) -> str:
    """Create a safe masked preview that never exposes the full flag."""
    cleaned = raw_flag.strip()
    if len(cleaned) <= 6:
        return "*" * len(cleaned)
    return f"{cleaned[:3]}{'*' * min(12, len(cleaned) - 6)}{cleaned[-3:]}"


def build_ctf_template(target: HtbTarget, notes: list[CtfNote] | None = None) -> str:
    """Generate the Section 11 structured Markdown CTF template without exposing flags."""
    notes_by_section: dict[str, list[str]] = {}
    for note in notes or []:
        notes_by_section.setdefault(note.section, []).append(
            f"### {note.title}\n{note.content_markdown.strip()}"
        )

    def section_body(name: str, fallback: str = "") -> str:
        items = notes_by_section.get(name)
        return "\n\n".join(items) if items else fallback

    return (
        f"# {target.name} — Hack The Box Write-up\n\n"
        f"- **Challenge Name:** {target.name}\n"
        f"- **Target IP:** {target.target_ip or 'User-configurable'}\n"
        f"- **Operating System:** {target.operating_system or 'Unknown'}\n"
        f"- **Category / Difficulty:** {target.category} / {target.difficulty}\n"
        f"- **Open Ports:** {target.discovered_services or 'Pending enumeration'}\n\n"
        f"## Services\n\n{section_body('Services', target.discovered_services or '_Document identified services here._')}\n\n"
        f"## Enumeration\n\n{section_body('Enumeration', '_Document nmap, SMB, HTTP, or DNS enumeration output._')}\n\n"
        f"## Findings\n\n{section_body('Findings', '_Document vulnerabilities and foothold path._')}\n\n"
        f"## Privilege Escalation\n\n{section_body('Privilege Escalation', '_Document local enumeration and privesc vectors._')}\n\n"
        f"## Flags\n\n"
        f"- **User Flag:** `[STORED ENCRYPTED — MASKED BY DEFAULT]`\n"
        f"- **Root Flag:** `[STORED ENCRYPTED — MASKED BY DEFAULT]`\n\n"
        f"## Lessons Learned\n\n{section_body('Lessons Learned', '_Summarize key takeaways and mitigation notes._')}\n"
    )


def search_challenges(db: Session, query: str | None = None, tag: str | None = None) -> list[HtbTarget]:
    """Search registered HTB challenges by name, category, services, or tag."""
    stmt = select(HtbTarget).order_by(HtbTarget.updated_at.desc())
    if query and query.strip():
        q = f"%{query.strip()}%"
        stmt = stmt.where(
            or_(
                HtbTarget.name.ilike(q),
                HtbTarget.category.ilike(q),
                HtbTarget.discovered_services.ilike(q),
                HtbTarget.tags.ilike(q),
            )
        )
    if tag and tag.strip():
        stmt = stmt.where(HtbTarget.tags.ilike(f"%{tag.strip()}%"))
    return list(db.scalars(stmt).all())


def list_notes(db: Session, target_id: int | None = None) -> list[CtfNote]:
    stmt = select(CtfNote).order_by(CtfNote.updated_at.desc())
    if target_id is not None:
        stmt = stmt.where(CtfNote.target_id == target_id)
    return list(db.scalars(stmt).all())


def create_note(
    db: Session,
    *,
    target_id: int,
    section: str,
    title: str,
    content_markdown: str,
) -> CtfNote:
    target = get_target(db, target_id)
    note = CtfNote(
        target_id=target.id,
        section=section.strip(),
        title=title.strip(),
        content_markdown=content_markdown,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    record_audit_log(
        db,
        actor="operator",
        action="ctf_note_created",
        resource_type="ctf_note",
        resource_id=str(note.id),
        details=f"Added {note.section} note '{note.title}' for {target.name}",
    )
    return note


def update_note(
    db: Session,
    note_id: int,
    *,
    section: str | None = None,
    title: str | None = None,
    content_markdown: str | None = None,
) -> CtfNote:
    note = db.scalar(select(CtfNote).where(CtfNote.id == note_id))
    if note is None:
        raise ValueError(f"CTF note #{note_id} not found.")
    if section is not None:
        note.section = section.strip()
    if title is not None:
        note.title = title.strip()
    if content_markdown is not None:
        note.content_markdown = content_markdown
    db.commit()
    db.refresh(note)
    return note


def delete_note(db: Session, note_id: int) -> dict:
    note = db.scalar(select(CtfNote).where(CtfNote.id == note_id))
    if note is None:
        raise ValueError(f"CTF note #{note_id} not found.")
    db.delete(note)
    db.commit()
    return {"deleted": True, "id": note_id}


def list_flags(db: Session, target_id: int | None = None) -> list[Flag]:
    """Return stored flags with masked previews only (never plaintext)."""
    stmt = select(Flag).order_by(Flag.captured_at.desc())
    if target_id is not None:
        stmt = stmt.where(Flag.target_id == target_id)
    return list(db.scalars(stmt).all())


def store_flag(
    db: Session,
    *,
    target_id: int,
    flag_type: str,
    flag_value: str,
    is_verified: bool = False,
) -> Flag:
    """Encrypt and store an HTB flag; plaintext is never stored or logged."""
    if flag_type not in {"user", "root", "challenge"}:
        raise ValueError("flag_type must be 'user', 'root', or 'challenge'.")
    cleaned = flag_value.strip()
    if len(cleaned) < 4:
        raise ValueError("Flag value is too short.")

    target = get_target(db, target_id)
    encrypted = _get_flag_fernet().encrypt(cleaned.encode("utf-8")).decode("utf-8")
    masked = mask_flag_value(cleaned)

    flag = Flag(
        target_id=target.id,
        flag_type=flag_type,
        encrypted_value=encrypted,
        masked_preview=masked,
        is_verified=is_verified,
    )
    db.add(flag)
    db.commit()
    db.refresh(flag)

    record_audit_log(
        db,
        actor="operator",
        action="flag_stored",
        resource_type="flag",
        resource_id=str(flag.id),
        details=f"Stored encrypted {flag_type} flag ({masked}) for {target.name}",
    )
    return flag


def reveal_flag(db: Session, flag_id: int) -> dict:
    """Explicitly decrypt a stored flag on operator confirmation and audit the reveal."""
    flag = db.scalar(select(Flag).where(Flag.id == flag_id))
    if flag is None:
        raise ValueError(f"Flag #{flag_id} not found.")
    plaintext = _get_flag_fernet().decrypt(flag.encrypted_value.encode("utf-8")).decode("utf-8")
    record_audit_log(
        db,
        actor="operator",
        action="flag_revealed",
        resource_type="flag",
        resource_id=str(flag.id),
        details=f"Operator revealed {flag.flag_type} flag for target #{flag.target_id}",
    )
    return {"id": flag.id, "flag_type": flag.flag_type, "value": plaintext}


def delete_flag(db: Session, flag_id: int) -> dict:
    flag = db.scalar(select(Flag).where(Flag.id == flag_id))
    if flag is None:
        raise ValueError(f"Flag #{flag_id} not found.")
    db.delete(flag)
    db.commit()
    return {"deleted": True, "id": flag_id}


def list_writeups(db: Session, target_id: int | None = None) -> list[Writeup]:
    stmt = select(Writeup).order_by(Writeup.updated_at.desc())
    if target_id is not None:
        stmt = stmt.where(Writeup.target_id == target_id)
    return list(db.scalars(stmt).all())


def create_or_update_writeup(
    db: Session,
    *,
    target_id: int,
    title: str,
    content_markdown: str,
    writeup_id: int | None = None,
) -> Writeup:
    target = get_target(db, target_id)
    if writeup_id is not None:
        writeup = db.scalar(select(Writeup).where(Writeup.id == writeup_id))
        if writeup is None:
            raise ValueError(f"Writeup #{writeup_id} not found.")
        writeup.title = title.strip()
        writeup.content_markdown = content_markdown
    else:
        writeup = Writeup(
            target_id=target.id,
            title=title.strip(),
            content_markdown=content_markdown,
        )
        db.add(writeup)
    db.commit()
    db.refresh(writeup)
    record_audit_log(
        db,
        actor="operator",
        action="writeup_saved",
        resource_type="writeup",
        resource_id=str(writeup.id),
        details=f"Saved writeup '{writeup.title}' for {target.name}",
    )
    return writeup


def mark_writeup_exported(db: Session, writeup_id: int) -> Writeup:
    writeup = db.scalar(select(Writeup).where(Writeup.id == writeup_id))
    if writeup is None:
        raise ValueError(f"Writeup #{writeup_id} not found.")
    writeup.is_exported = True
    db.commit()
    db.refresh(writeup)
    record_audit_log(
        db,
        actor="operator",
        action="writeup_exported",
        resource_type="writeup",
        resource_id=str(writeup.id),
        details=f"Exported writeup '{writeup.title}' as Markdown",
    )
    return writeup


def generate_target_writeup_template(db: Session, target_id: int) -> dict:
    target = get_target(db, target_id)
    notes = list_notes(db, target_id=target.id)
    return {
        "target_id": target.id,
        "title": f"{target.name} Write-up",
        "content_markdown": build_ctf_template(target, notes),
    }
