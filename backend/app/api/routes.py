"""Phase 1 REST and WebSocket API routes."""

import asyncio
from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import verify_api_token
from app.database.session import SessionLocal, get_db
from app.models.core_models import ApplicationSetting, AuditLog, VirtualMachine
from app.schemas.status import (
    AuditLogEntry,
    DashboardStatusResponse,
    HealthResponse,
    SettingItem,
    SettingUpdateRequest,
    VirtualMachineInfo,
)
from app.services.audit_service import record_audit_log
from app.services.status_service import get_dashboard_status, get_health_status
from app.services.vbox_detector import inspect_virtualbox

router = APIRouter(prefix="/api/v1", tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """Return backend health and SQLite verification status."""
    return get_health_status(db, settings.app_name, settings.app_version)


@router.get("/dashboard/status", response_model=DashboardStatusResponse)
def dashboard_status(db: Session = Depends(get_db)) -> DashboardStatusResponse:
    """Return live dashboard status metrics from system, VirtualBox, and SQLite."""
    return get_dashboard_status(db)


@router.get("/virtualbox/vms", response_model=list[VirtualMachineInfo])
def list_virtualbox_vms(db: Session = Depends(get_db)) -> list[VirtualMachineInfo]:
    """Return detected VirtualBox VMs (selection workflow expanded in Phase 2)."""
    inspect_virtualbox()
    get_dashboard_status(db)
    vms = db.scalars(select(VirtualMachine).order_by(VirtualMachine.name.asc())).all()
    return [
        VirtualMachineInfo(
            vbox_uuid=vm.vbox_uuid,
            name=vm.name,
            state=vm.state,
            is_kali_selected=vm.is_kali_selected,
        )
        for vm in vms
    ]


@router.get("/audit-logs", response_model=list[AuditLogEntry])
def list_audit_logs(
    limit: int = Query(default=25, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[AuditLogEntry]:
    """Return recent audit log entries."""
    logs = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)).all()
    return [AuditLogEntry.model_validate(entry) for entry in logs]


@router.get("/settings", response_model=list[SettingItem])
def list_settings(db: Session = Depends(get_db)) -> list[SettingItem]:
    """Return non-secret persisted application settings."""
    items = db.scalars(
        select(ApplicationSetting)
        .where(ApplicationSetting.is_encrypted.is_(False))
        .order_by(ApplicationSetting.key.asc())
    ).all()
    return [SettingItem.model_validate(item) for item in items]


@router.put("/settings", response_model=SettingItem)
def upsert_setting(
    payload: SettingUpdateRequest,
    db: Session = Depends(get_db),
) -> SettingItem:
    """Create or update an application setting and log the change."""
    setting = db.scalar(
        select(ApplicationSetting).where(ApplicationSetting.key == payload.key)
    )
    if setting is None:
        setting = ApplicationSetting(
            key=payload.key,
            value=payload.value,
            value_type=payload.value_type,
            description=payload.description,
        )
        db.add(setting)
    else:
        setting.value = payload.value
        setting.value_type = payload.value_type
        if payload.description is not None:
            setting.description = payload.description
    db.commit()
    db.refresh(setting)

    record_audit_log(
        db,
        actor="operator",
        action="setting_updated",
        resource_type="application_setting",
        resource_id=setting.key,
        details=f"Updated setting {setting.key}",
    )
    return SettingItem.model_validate(setting)


ws_router = APIRouter()


@ws_router.websocket("/ws/status")
async def status_websocket(websocket: WebSocket) -> None:
    """Stream periodic live status updates to the desktop client."""
    if not verify_api_token(websocket.query_params.get("token")):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    try:
        while True:
            with SessionLocal() as db:
                payload = get_dashboard_status(db).model_dump(mode="json")
            await websocket.send_json(payload)
            await asyncio.sleep(5)
    except WebSocketDisconnect:
        return
