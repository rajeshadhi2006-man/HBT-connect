"""Phase 5 API routes: CTF Workspace, Encrypted Flags, Write-ups, and Daily Progress."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.ctf_progress import (
    CtfNoteCreate,
    CtfNoteOut,
    CtfNoteUpdate,
    DailyProgressUpsertRequest,
    FlagCreateRequest,
    FlagMaskedOut,
    FlagRevealRequest,
    WriteupOut,
    WriteupSaveRequest,
)
from app.schemas.targets_recon import HtbTargetOut
from app.services.ctf_service import (
    create_note,
    create_or_update_writeup,
    delete_flag,
    delete_note,
    generate_target_writeup_template,
    list_flags,
    list_notes,
    list_writeups,
    mark_writeup_exported,
    reveal_flag,
    search_challenges,
    store_flag,
    update_note,
)
from app.services.progress_service import get_progress_summary, upsert_daily_progress

router = APIRouter(prefix="/api/v1", tags=["ctf-progress"])


@router.get("/ctf/search", response_model=list[HtbTargetOut])
def search_ctf_challenges(
    q: str | None = Query(default=None),
    tag: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[HtbTargetOut]:
    return [HtbTargetOut.model_validate(item) for item in search_challenges(db, query=q, tag=tag)]


@router.get("/ctf/notes", response_model=list[CtfNoteOut])
def get_notes(
    target_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[CtfNoteOut]:
    return [CtfNoteOut.model_validate(n) for n in list_notes(db, target_id=target_id)]


@router.post("/ctf/notes", response_model=CtfNoteOut)
def add_note(payload: CtfNoteCreate, db: Session = Depends(get_db)) -> CtfNoteOut:
    try:
        return CtfNoteOut.model_validate(create_note(db, **payload.model_dump()))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/ctf/notes/{note_id}", response_model=CtfNoteOut)
def edit_note(note_id: int, payload: CtfNoteUpdate, db: Session = Depends(get_db)) -> CtfNoteOut:
    try:
        return CtfNoteOut.model_validate(
            update_note(db, note_id, **payload.model_dump(exclude_unset=True))
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/ctf/notes/{note_id}")
def remove_note(note_id: int, db: Session = Depends(get_db)) -> dict:
    try:
        return delete_note(db, note_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/flags", response_model=list[FlagMaskedOut])
def get_flags(
    target_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[FlagMaskedOut]:
    """List captured flags with masked previews only (never plaintext by default)."""
    return [FlagMaskedOut.model_validate(f) for f in list_flags(db, target_id=target_id)]


@router.post("/flags", response_model=FlagMaskedOut)
def add_flag(payload: FlagCreateRequest, db: Session = Depends(get_db)) -> FlagMaskedOut:
    try:
        return FlagMaskedOut.model_validate(store_flag(db, **payload.model_dump()))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/flags/{flag_id}/reveal")
def reveal_flag_endpoint(
    flag_id: int,
    payload: FlagRevealRequest,
    db: Session = Depends(get_db),
) -> dict:
    if not payload.confirm:
        raise HTTPException(status_code=400, detail="Confirmation required to reveal an encrypted flag.")
    try:
        return reveal_flag(db, flag_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/flags/{flag_id}")
def remove_flag(flag_id: int, db: Session = Depends(get_db)) -> dict:
    try:
        return delete_flag(db, flag_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/writeups", response_model=list[WriteupOut])
def get_writeups(
    target_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[WriteupOut]:
    return [WriteupOut.model_validate(w) for w in list_writeups(db, target_id=target_id)]


@router.get("/writeups/template/{target_id}")
def get_writeup_template(target_id: int, db: Session = Depends(get_db)) -> dict:
    try:
        return generate_target_writeup_template(db, target_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/writeups", response_model=WriteupOut)
def save_writeup(payload: WriteupSaveRequest, db: Session = Depends(get_db)) -> WriteupOut:
    try:
        return WriteupOut.model_validate(create_or_update_writeup(db, **payload.model_dump()))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/writeups/{writeup_id}/export", response_model=WriteupOut)
def export_writeup(writeup_id: int, db: Session = Depends(get_db)) -> WriteupOut:
    try:
        return WriteupOut.model_validate(mark_writeup_exported(db, writeup_id))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/progress/summary")
def progress_summary(
    days: int = Query(default=14, ge=7, le=30),
    db: Session = Depends(get_db),
) -> dict:
    return get_progress_summary(db, days=days)


@router.put("/progress/daily")
def update_daily_progress(
    payload: DailyProgressUpsertRequest,
    db: Session = Depends(get_db),
) -> dict:
    row = upsert_daily_progress(db, **payload.model_dump())
    return {
        "log_date": row.log_date.isoformat(),
        "challenges_completed": row.challenges_completed,
        "learning_hours": row.learning_hours,
        "easy_count": row.easy_count,
        "medium_count": row.medium_count,
        "hard_count": row.hard_count,
        "notes": row.notes,
    }
