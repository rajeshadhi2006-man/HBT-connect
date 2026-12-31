"""AI Kali Unit API routes: activation, authorized HTB link validation, execution, and terminal guidance."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.services.ai_unit_service import (
    analyze_terminal_context,
    get_ai_unit_state,
    run_ai_unit,
    update_ai_unit_config,
)

router = APIRouter(prefix="/api/v1/ai-unit", tags=["ai-unit"])


class AiUnitConfigRequest(BaseModel):
    activated: bool | None = None
    execution_mode: str | None = Field(default=None, max_length=32)
    provider: str | None = Field(default=None, max_length=32)
    model: str | None = Field(default=None, max_length=128)
    endpoint_url: str | None = Field(default=None, max_length=256)
    api_key: str | None = Field(default=None, max_length=512)
    authorized_link: str | None = Field(default=None, max_length=512)
    target_ip: str | None = Field(default=None, max_length=64)
    target_name: str | None = Field(default=None, max_length=128)
    authorization_confirmed: bool | None = None


class AiUnitRunRequest(BaseModel):
    target_id: int | None = None
    authorized_link: str | None = Field(default=None, max_length=512)
    target_ip: str | None = Field(default=None, max_length=64)
    target_name: str | None = Field(default=None, max_length=128)
    activate_now: bool = False
    authorization_confirmed: bool | None = None


class AiUnitAnalyzeRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    terminal_output: str = Field(default="", max_length=20000)


@router.get("/state")
def ai_unit_state(db: Session = Depends(get_db)) -> dict:
    """Return AI Kali Unit activation state, authorized scope, and last report (no secrets)."""
    return get_ai_unit_state(db)


@router.put("/config")
def ai_unit_update_config(payload: AiUnitConfigRequest, db: Session = Depends(get_db)) -> dict:
    """Update AI Kali Unit activation, authorized HTB link, and optional encrypted provider key."""
    try:
        return update_ai_unit_config(db, **payload.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/run")
def ai_unit_execute(payload: AiUnitRunRequest, db: Session = Depends(get_db)) -> dict:
    """Execute the activated AI Kali Unit pipeline on the authorized HTB target/link."""
    try:
        return run_ai_unit(db, **payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI Kali Unit failed: {exc}") from exc


@router.post("/analyze")
def ai_unit_analyze(payload: AiUnitAnalyzeRequest, db: Session = Depends(get_db)) -> dict:
    """Analyze Kali terminal output or answer an enumeration question for the active HTB target."""
    try:
        return analyze_terminal_context(
            db,
            question=payload.question,
            terminal_output=payload.terminal_output,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
