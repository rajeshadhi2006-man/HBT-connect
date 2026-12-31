"""Phase 4 REST and WebSocket routes: Terminal, HTB Targets, and Reconnaissance."""

import re
from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import verify_api_token
from app.database.session import get_db
from app.models.ctf_models import CommandHistory
from app.schemas.targets_recon import (
    ChallengeSessionOut,
    CommandHistoryOut,
    HtbTargetCreate,
    HtbTargetOut,
    HtbTargetUpdate,
    ReconExecuteRequest,
    ReconPreviewRequest,
    ReconProfileInfo,
    ScanHistoryOut,
    StopSessionRequest,
)
from app.services.auto_enum_service import auto_enumerate_htb_target
from app.services.recon_service import (
    execute_recon_scan,
    list_recon_profiles,
    list_scan_history,
    preview_recon_command,
)
from app.services.target_service import (
    create_target,
    delete_target,
    list_target_sessions,
    list_targets,
    seed_dancing_starter,
    start_challenge_session,
    stop_challenge_session,
    update_target,
)
from app.services.terminal_service import open_external_ssh_terminal, run_ssh_terminal_websocket

router = APIRouter(prefix="/api/v1", tags=["targets-recon-terminal"])
terminal_ws_router = APIRouter()

_SESSION_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


@router.get("/targets", response_model=list[HtbTargetOut])
def get_targets(db: Session = Depends(get_db)) -> list[HtbTargetOut]:
    return [HtbTargetOut.model_validate(item) for item in list_targets(db)]


@router.post("/targets", response_model=HtbTargetOut)
def add_target(payload: HtbTargetCreate, db: Session = Depends(get_db)) -> HtbTargetOut:
    try:
        target = create_target(db, **payload.model_dump())
        return HtbTargetOut.model_validate(target)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/targets/seed-dancing", response_model=HtbTargetOut)
def seed_dancing(db: Session = Depends(get_db)) -> HtbTargetOut:
    """Create the initial Dancing (Tier 0 SMB) starter target with user-configurable IP."""
    return HtbTargetOut.model_validate(seed_dancing_starter(db))


@router.put("/targets/{target_id}", response_model=HtbTargetOut)
def edit_target(
    target_id: int,
    payload: HtbTargetUpdate,
    db: Session = Depends(get_db),
) -> HtbTargetOut:
    try:
        target = update_target(db, target_id, **payload.model_dump(exclude_unset=True))
        return HtbTargetOut.model_validate(target)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/targets/{target_id}")
def remove_target(
    target_id: int,
    confirm: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> dict:
    if not confirm:
        raise HTTPException(status_code=400, detail="Confirmation required to delete a target.")
    try:
        return delete_target(db, target_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/targets/sessions", response_model=list[ChallengeSessionOut])
def get_sessions(
    target_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[ChallengeSessionOut]:
    return [ChallengeSessionOut.model_validate(s) for s in list_target_sessions(db, target_id=target_id)]


@router.post("/targets/{target_id}/sessions/start", response_model=ChallengeSessionOut)
def start_session_endpoint(target_id: int, db: Session = Depends(get_db)) -> ChallengeSessionOut:
    try:
        return ChallengeSessionOut.model_validate(start_challenge_session(db, target_id))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/targets/{target_id}/auto-enumerate")
def auto_enumerate_endpoint(
    target_id: int,
    payload: dict,
    db: Session = Depends(get_db),
) -> dict:
    """Run automated ping-safe Nmap + service follow-up enumeration + CTF notes setup on a registered HTB target."""
    if not payload.get("confirm", False):
        raise HTTPException(status_code=400, detail="Confirmation required to run auto-enumeration.")
    try:
        return auto_enumerate_htb_target(db, target_id=target_id, confirm=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Auto-enumeration failed: {exc}") from exc


@router.post("/targets/sessions/{session_id}/stop", response_model=ChallengeSessionOut)
def stop_session_endpoint(
    session_id: int,
    payload: StopSessionRequest,
    db: Session = Depends(get_db),
) -> ChallengeSessionOut:
    try:
        return ChallengeSessionOut.model_validate(
            stop_challenge_session(db, session_id, summary=payload.summary)
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/recon/profiles", response_model=list[ReconProfileInfo])
def get_recon_profiles() -> list[ReconProfileInfo]:
    return [ReconProfileInfo(**p) for p in list_recon_profiles()]


@router.post("/recon/preview")
def preview_recon(payload: ReconPreviewRequest, db: Session = Depends(get_db)) -> dict:
    try:
        return preview_recon_command(
            db,
            target_id=payload.target_id,
            profile=payload.profile,
            ports=payload.ports,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/recon/execute", response_model=ScanHistoryOut)
def execute_recon(payload: ReconExecuteRequest, db: Session = Depends(get_db)) -> ScanHistoryOut:
    try:
        scan = execute_recon_scan(
            db,
            target_id=payload.target_id,
            profile=payload.profile,
            ports=payload.ports,
            timeout_seconds=payload.timeout_seconds,
            confirm=payload.confirm,
        )
        return ScanHistoryOut.model_validate(scan)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/recon/history", response_model=list[ScanHistoryOut])
def recon_history(
    target_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[ScanHistoryOut]:
    return [ScanHistoryOut.model_validate(item) for item in list_scan_history(db, target_id=target_id)]


@router.get("/terminal/history", response_model=list[CommandHistoryOut])
def terminal_command_history(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[CommandHistoryOut]:
    rows = db.scalars(select(CommandHistory).order_by(CommandHistory.id.desc()).limit(limit)).all()
    return [CommandHistoryOut.model_validate(r) for r in rows]


@router.post("/terminal/open-external")
def launch_external_kali_terminal(db: Session = Depends(get_db)) -> dict:
    """Open a native OS terminal window connected over SSH to the selected Kali VM."""
    try:
        return open_external_ssh_terminal(db)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to launch external Kali terminal: {exc}") from exc


@terminal_ws_router.websocket("/ws/terminal/{session_id}")
async def terminal_websocket(websocket: WebSocket, session_id: str) -> None:
    if not verify_api_token(websocket.query_params.get("token")):
        await websocket.close(code=1008)
        return
    if not _SESSION_ID_RE.match(session_id):
        await websocket.close(code=1008)
        return
    await run_ssh_terminal_websocket(websocket, session_id)
