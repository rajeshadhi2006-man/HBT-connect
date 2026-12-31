"""Quickstart one-click connect API routes."""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.services.quickstart_service import get_quickstart_state, run_one_click_connect
from app.services.watchdog_service import get_autonomous_config, update_autonomous_config

router = APIRouter(prefix="/api/v1/quickstart", tags=["quickstart"])


class AutonomousConfigUpdateRequest(BaseModel):
    auto_keepalive: bool | None = None
    auto_start_vm: bool | None = None
    auto_reconnect_vpn: bool | None = None


class QuickConnectRequest(BaseModel):
    vbox_uuid: str | None = None
    ssh_host: str | None = Field(default=None, max_length=128)
    ssh_port: int = Field(default=22, ge=1, le=65535)
    ssh_username: str = Field(default="kali", min_length=1, max_length=64)
    ssh_password: str | None = Field(default=None, max_length=256)
    ovpn_profile_name: str | None = Field(default=None, max_length=80)
    ovpn_content: str | None = Field(default=None, max_length=100000)
    windows_ovpn_path: str | None = Field(default=None, max_length=512)


@router.get("/state")
def quickstart_state(
    probe: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> dict:
    """Return simplified VM, auto-discovered Kali IP, Windows .ovpn, and VPN status."""
    return get_quickstart_state(db, probe_network=probe)


@router.post("/connect")
def quickstart_connect(
    payload: QuickConnectRequest,
    db: Session = Depends(get_db),
) -> dict:
    """Run one-click VM + Auto-IP + SSH + Kali Agent + HTB VPN connection pipeline."""
    try:
        return run_one_click_connect(db, **payload.model_dump())
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Quick connect failed: {exc}") from exc


@router.get("/autonomous")
def autonomous_status(db: Session = Depends(get_db)) -> dict:
    """Get 24/7 autonomous lab watchdog configuration and live heartbeat state."""
    return get_autonomous_config(db)


@router.put("/autonomous")
def autonomous_update(
    payload: AutonomousConfigUpdateRequest,
    db: Session = Depends(get_db),
) -> dict:
    """Update 24/7 autonomous keep-alive toggles."""
    return update_autonomous_config(
        db,
        auto_keepalive=payload.auto_keepalive,
        auto_start_vm=payload.auto_start_vm,
        auto_reconnect_vpn=payload.auto_reconnect_vpn,
    )
