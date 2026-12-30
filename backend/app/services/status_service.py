"""Real system, database, VirtualBox, and lab status aggregation service."""

import platform
import socket
import time
from datetime import date, datetime, timezone

import psutil
from sqlalchemy import func, inspect, select, text
from sqlalchemy.orm import Session

from app.models.core_models import AuditLog, Device, VirtualMachine
from app.models.ctf_models import ChallengeSession, DailyProgress, HtbTarget
from app.models.network_models import VpnSession
from app.schemas.status import (
    AuditLogEntry,
    DashboardStatusResponse,
    HealthResponse,
    HostMetrics,
    NetworkStatusSummary,
    TargetProgressSummary,
    VirtualBoxSummary,
    VpnStatusSummary,
)
from app.services.audit_service import record_audit_log
from app.services.ssh_service import get_cached_kali_telemetry
from app.services.vbox_detector import inspect_virtualbox

_START_TIME = time.monotonic()


def _check_internet_connectivity(timeout: float = 1.0) -> bool:
    """Perform a lightweight TCP reachability check without external shell commands."""
    for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53)):
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            continue
    return False


def _sync_detected_vms(db: Session, detected_vms: list) -> VirtualMachine | None:
    """Upsert detected VirtualBox VMs and return the user-selected Kali VM if configured."""
    existing_by_uuid = {
        vm.vbox_uuid: vm for vm in db.scalars(select(VirtualMachine)).all()
    }
    changed = False

    for dvm in detected_vms:
        vm = existing_by_uuid.get(dvm.vbox_uuid)
        if vm is None:
            vm = VirtualMachine(
                vbox_uuid=dvm.vbox_uuid,
                name=dvm.name,
                state=dvm.state,
                is_kali_selected=False,
            )
            db.add(vm)
            changed = True
        else:
            if vm.name != dvm.name or vm.state != dvm.state:
                vm.name = dvm.name
                vm.state = dvm.state
                changed = True

    if changed:
        db.commit()

    return db.scalar(
        select(VirtualMachine).where(VirtualMachine.is_kali_selected.is_(True))
    )


def get_health_status(db: Session, app_name: str, app_version: str) -> HealthResponse:
    """Verify database connectivity and inspect table count."""
    db_ok = False
    table_count = 0
    try:
        db.execute(text("SELECT 1"))
        inspector = inspect(db.get_bind())
        table_count = len(inspector.get_table_names())
        db_ok = True
    except Exception:
        db_ok = False

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        service=app_name,
        version=app_version,
        database_connected=db_ok,
        database_tables=table_count,
        timestamp_utc=datetime.now(timezone.utc),
    )


def get_dashboard_status(db: Session) -> DashboardStatusResponse:
    """Gather live telemetry across Windows host, SQLite DB, VirtualBox, and lab entities."""
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    vbox_raw = inspect_virtualbox()
    selected_vm = _sync_detected_vms(db, vbox_raw["vms"]) if db_ok else None

    vbox_summary = VirtualBoxSummary(
        installed=vbox_raw["installed"],
        vboxmanage_path=vbox_raw["vboxmanage_path"],
        version=vbox_raw["version"],
        registered_vms_count=len(vbox_raw["vms"]),
        running_vms_count=vbox_raw["running_count"],
        selected_kali_vm_name=selected_vm.name if selected_vm else None,
        selected_kali_vm_uuid=selected_vm.vbox_uuid if selected_vm else None,
        selected_kali_vm_state=selected_vm.state if selected_vm else "not_configured",
    )

    latest_vpn = (
        db.scalar(select(VpnSession).order_by(VpnSession.id.desc()).limit(1))
        if db_ok
        else None
    )
    kali_telemetry = get_cached_kali_telemetry()
    kali_health = kali_telemetry.get("health", {}) if kali_telemetry else {}
    kali_vpn = kali_telemetry.get("vpn", {}) if kali_telemetry else {}

    vpn_status_val = (
        "connected"
        if kali_vpn.get("openvpn_running") and kali_vpn.get("vpn_ip")
        else (
            latest_vpn.status
            if latest_vpn and latest_vpn.status in {"connected", "connecting", "disconnected", "error"}
            else "disconnected"
        )
    )
    tun0_status_val = (
        "up"
        if kali_vpn.get("tun0_present") and kali_vpn.get("vpn_ip")
        else (
            "down"
            if kali_vpn.get("tun0_present")
            else (
                "up"
                if (latest_vpn and latest_vpn.status == "connected" and latest_vpn.vpn_ip)
                else "not_detected"
            )
        )
    )

    vpn_summary = VpnStatusSummary(
        status=vpn_status_val,
        tun0_status=tun0_status_val,
        vpn_ip=kali_vpn.get("vpn_ip") or (latest_vpn.vpn_ip if latest_vpn else None),
        profile_name=latest_vpn.profile_name if latest_vpn else None,
    )

    kali_device = (
        db.scalar(
            select(Device)
            .where(Device.device_type == "kali_agent")
            .order_by(Device.id.desc())
            .limit(1)
        )
        if db_ok
        else None
    )

    active_session = (
        db.scalar(
            select(ChallengeSession)
            .where(ChallengeSession.status == "active")
            .order_by(ChallengeSession.id.desc())
            .limit(1)
        )
        if db_ok
        else None
    )
    active_target = active_session.target if active_session else None
    if active_target is None and db_ok:
        active_target = db.scalar(
            select(HtbTarget)
            .where(HtbTarget.status == "in_progress")
            .order_by(HtbTarget.updated_at.desc())
            .limit(1)
        )

    network_summary = NetworkStatusSummary(
        kali_agent_status=kali_device.status if kali_device and kali_device.status in {"connected", "disconnected", "not_configured"} else "not_configured",
        kali_ip=(selected_vm.guest_ip if selected_vm and selected_vm.guest_ip else (kali_device.ip_address if kali_device else None)),
        internet_connectivity=_check_internet_connectivity(),
        target_connectivity="unreachable" if (active_target and active_target.target_ip) else "no_target",
    )

    vm_mem = psutil.virtual_memory()
    host_metrics = HostMetrics(
        cpu_percent=round(psutil.cpu_percent(interval=0.1), 1),
        ram_percent=round(vm_mem.percent, 1),
        ram_used_gb=round(vm_mem.used / (1024**3), 2),
        ram_total_gb=round(vm_mem.total / (1024**3), 2),
        platform=f"{platform.system()} {platform.release()}",
        uptime_seconds=int(time.monotonic() - _START_TIME),
    )

    today = date.today()
    today_progress = (
        db.scalar(select(DailyProgress).where(DailyProgress.log_date == today))
        if db_ok
        else None
    )
    total_completed = (
        db.scalar(
            select(func.count(HtbTarget.id)).where(HtbTarget.status == "completed")
        )
        or 0
        if db_ok
        else 0
    )
    total_targets = (
        db.scalar(select(func.count(HtbTarget.id))) or 0 if db_ok else 0
    )

    progress_summary = TargetProgressSummary(
        active_target_name=active_target.name if active_target else None,
        active_target_ip=active_target.target_ip if active_target else None,
        active_challenge_category=active_target.category if active_target else None,
        daily_challenges_completed=today_progress.challenges_completed if today_progress else 0,
        total_challenges_completed=total_completed,
        total_targets=total_targets,
    )

    logs = (
        list(db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(10)).all())
        if db_ok
        else []
    )

    return DashboardStatusResponse(
        backend_online=True,
        database_connected=db_ok,
        virtualbox=vbox_summary,
        vpn=vpn_summary,
        network=network_summary,
        host_metrics=host_metrics,
        kali_metrics_available=bool(kali_health),
        kali_cpu_percent=kali_health.get("cpu_percent"),
        kali_ram_percent=kali_health.get("ram_percent"),
        progress=progress_summary,
        recent_activities=[AuditLogEntry.model_validate(item) for item in logs],
        timestamp_utc=datetime.now(timezone.utc),
    )
