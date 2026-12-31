"""24/7 Autonomous Lab Watchdog: keeps Kali VM, SSH/Agent, and HTB VPN tun0 connected."""

import asyncio
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.models.core_models import ApplicationSetting, Device, VirtualMachine
from app.models.network_models import VpnSession
from app.services.audit_service import record_audit_log
from app.services.ssh_service import fetch_kali_status, get_setting_value, upsert_setting_value
from app.services.vbox_manager import get_detailed_vms, start_vm
from app.services.vpn_service import connect_vpn, get_vpn_status, list_vpn_profiles

_WATCHDOG_STATE: dict = {
    "running": False,
    "last_tick_utc": None,
    "last_action": "idle",
    "last_error": None,
    "last_vpn_reconnect_ts": 0.0,
}


def get_autonomous_config(db: Session) -> dict:
    """Return persisted 24/7 autonomous watchdog settings and runtime state."""
    return {
        "auto_keepalive": get_setting_value(db, "autonomous.auto_keepalive", "true") == "true",
        "auto_start_vm": get_setting_value(db, "autonomous.auto_start_vm", "true") == "true",
        "auto_reconnect_vpn": get_setting_value(db, "vpn.auto_reconnect", "true") == "true",
        "runtime": dict(_WATCHDOG_STATE),
    }


def update_autonomous_config(
    db: Session,
    *,
    auto_keepalive: bool | None = None,
    auto_start_vm: bool | None = None,
    auto_reconnect_vpn: bool | None = None,
) -> dict:
    """Persist autonomous watchdog preferences in SQLite."""
    if auto_keepalive is not None:
        upsert_setting_value(
            db,
            "autonomous.auto_keepalive",
            "true" if auto_keepalive else "false",
            "Enable 24/7 autonomous Kali VM and HTB VPN keep-alive",
        )
    if auto_start_vm is not None:
        upsert_setting_value(
            db,
            "autonomous.auto_start_vm",
            "true" if auto_start_vm else "false",
            "Automatically start selected Kali VM if stopped",
        )
    if auto_reconnect_vpn is not None:
        upsert_setting_value(
            db,
            "vpn.auto_reconnect",
            "true" if auto_reconnect_vpn else "false",
            "Safely reconnect HTB OpenVPN if tun0 drops",
        )
    record_audit_log(
        db,
        actor="operator",
        action="autonomous_config_updated",
        resource_type="application_setting",
        details="Updated 24/7 autonomous lab watchdog configuration.",
    )
    return get_autonomous_config(db)


def run_watchdog_tick_sync() -> None:
    """Single synchronous keep-alive pass executed safely in a worker thread."""
    now = datetime.now(timezone.utc)
    _WATCHDOG_STATE["last_tick_utc"] = now.isoformat()
    _WATCHDOG_STATE["last_error"] = None

    with SessionLocal() as db:
        cfg = get_autonomous_config(db)
        if not cfg["auto_keepalive"]:
            _WATCHDOG_STATE["last_action"] = "paused"
            return

        selected_vm = db.scalar(
            select(VirtualMachine).where(VirtualMachine.is_kali_selected.is_(True))
        )
        device = db.scalar(
            select(Device).where(Device.device_type == "kali_agent").order_by(Device.id.desc()).limit(1)
        )
        if selected_vm is None or not selected_vm.guest_ip or not selected_vm.ssh_username:
            _WATCHDOG_STATE["last_action"] = "awaiting_pairing"
            return

        # 1. Ensure selected Kali VM is running if configured
        try:
            vms = get_detailed_vms(db)
            vm_info = next((v for v in vms if v["vbox_uuid"] == selected_vm.vbox_uuid), None)
            if vm_info and vm_info["state"] != "running":
                if cfg["auto_start_vm"]:
                    start_vm(db, selected_vm.vbox_uuid, mode="headless")
                    _WATCHDOG_STATE["last_action"] = f"started_vm:{selected_vm.name}"
                else:
                    _WATCHDOG_STATE["last_action"] = "vm_stopped"
                return
        except Exception as exc:
            _WATCHDOG_STATE["last_error"] = str(exc)
            return

        # 2. Refresh live Kali agent telemetry
        try:
            fetch_kali_status(db)
        except Exception as exc:
            _WATCHDOG_STATE["last_action"] = "ssh_waiting"
            _WATCHDOG_STATE["last_error"] = str(exc)
            return

        # 3. Check HTB OpenVPN / tun0 and auto-heal if dropped
        if cfg["auto_reconnect_vpn"]:
            try:
                vpn = get_vpn_status(db)
                if vpn.get("status") != "connected":
                    last_session = db.scalar(
                        select(VpnSession)
                        .where(VpnSession.vm_id == selected_vm.id)
                        .order_by(VpnSession.id.desc())
                        .limit(1)
                    )
                    profiles = list_vpn_profiles(db)
                    target_profile = (
                        last_session.profile_name
                        if last_session and last_session.status != "disconnected"
                        else (profiles[0]["name"] if profiles else None)
                    )
                    # Only auto-reconnect if previously active or a profile is ready, with 30s cooldown
                    elapsed = now.timestamp() - float(_WATCHDOG_STATE["last_vpn_reconnect_ts"])
                    if target_profile and (last_session is None or last_session.status != "disconnected") and elapsed >= 30.0:
                        _WATCHDOG_STATE["last_vpn_reconnect_ts"] = now.timestamp()
                        connect_vpn(db, target_profile)
                        _WATCHDOG_STATE["last_action"] = f"reconnected_vpn:{target_profile}"
                        return
                _WATCHDOG_STATE["last_action"] = (
                    f"healthy_tun0:{vpn.get('vpn_ip')}" if vpn.get("vpn_ip") else "kali_connected"
                )
            except Exception as exc:
                _WATCHDOG_STATE["last_error"] = str(exc)
        else:
            _WATCHDOG_STATE["last_action"] = "kali_connected"


async def watchdog_loop() -> None:
    """Background asyncio loop executing non-blocking lab keep-alive ticks every 30 seconds."""
    _WATCHDOG_STATE["running"] = True
    try:
        # Initial brief delay so uvicorn finishes binding cleanly first
        await asyncio.sleep(3)
        while True:
            try:
                await asyncio.to_thread(run_watchdog_tick_sync)
            except Exception as exc:
                _WATCHDOG_STATE["last_error"] = str(exc)
            await asyncio.sleep(30)
    except asyncio.CancelledError:
        _WATCHDOG_STATE["running"] = False
        raise
