"""Phase 3 API routes: HTB OpenVPN management and Kali network diagnostics."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.vpn_network import (
    PingRequest,
    PortCheckRequest,
    VpnConnectRequest,
    VpnLogsResponse,
    VpnProfileImportRequest,
    VpnProfileMeta,
    VpnStatusResponse,
)
from app.services.network_service import (
    check_tcp_port,
    get_network_monitor,
    ping_target,
    traceroute_target,
)
from app.services.vpn_service import (
    connect_vpn,
    delete_vpn_profile,
    disconnect_vpn,
    get_vpn_logs,
    get_vpn_status,
    import_ovpn_profile,
    list_vpn_profiles,
    retry_vpn_connection,
)

router = APIRouter(prefix="/api/v1", tags=["vpn-network"])


@router.get("/vpn/profiles", response_model=list[VpnProfileMeta])
def get_vpn_profiles(db: Session = Depends(get_db)) -> list[VpnProfileMeta]:
    """List imported .ovpn profiles (metadata only; keys and certs are never returned)."""
    return [VpnProfileMeta(**item) for item in list_vpn_profiles(db)]


@router.post("/vpn/profiles", response_model=VpnProfileMeta)
def create_vpn_profile(
    payload: VpnProfileImportRequest,
    db: Session = Depends(get_db),
) -> VpnProfileMeta:
    """Validate, encrypt, and store an HTB .ovpn configuration."""
    try:
        return VpnProfileMeta(**import_ovpn_profile(db, payload.name, payload.content))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/vpn/profiles/{profile_name}")
def remove_vpn_profile(
    profile_name: str,
    confirm: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> dict:
    """Delete an imported .ovpn profile (requires confirmation)."""
    if not confirm:
        raise HTTPException(status_code=400, detail="Confirmation required to delete a VPN profile.")
    try:
        return delete_vpn_profile(db, profile_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/vpn/status", response_model=VpnStatusResponse)
def vpn_status(db: Session = Depends(get_db)) -> VpnStatusResponse:
    """Get live OpenVPN and tun0 status inside Kali."""
    try:
        return VpnStatusResponse(**get_vpn_status(db))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/vpn/connect", response_model=VpnStatusResponse)
def vpn_connect(payload: VpnConnectRequest, db: Session = Depends(get_db)) -> VpnStatusResponse:
    """Upload profile over SFTP and start OpenVPN inside Kali."""
    try:
        return VpnStatusResponse(**connect_vpn(db, payload.profile_name))
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"VPN connect failed: {exc}") from exc


@router.post("/vpn/disconnect", response_model=VpnStatusResponse)
def vpn_disconnect(db: Session = Depends(get_db)) -> VpnStatusResponse:
    """Disconnect active OpenVPN process inside Kali."""
    try:
        return VpnStatusResponse(**disconnect_vpn(db))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"VPN disconnect failed: {exc}") from exc


@router.post("/vpn/retry", response_model=VpnStatusResponse)
def vpn_retry(db: Session = Depends(get_db)) -> VpnStatusResponse:
    """Safely retry the most recent VPN connection with cooldown enforcement."""
    try:
        return VpnStatusResponse(**retry_vpn_connection(db))
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"VPN retry failed: {exc}") from exc


@router.get("/vpn/logs", response_model=VpnLogsResponse)
def vpn_logs(
    lines: int = Query(default=80, ge=10, le=200),
    db: Session = Depends(get_db),
) -> VpnLogsResponse:
    """Fetch secret-redacted OpenVPN logs from Kali."""
    try:
        return VpnLogsResponse(**get_vpn_logs(db, lines=lines))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to read VPN logs: {exc}") from exc


@router.get("/network/monitor")
def network_monitor(
    target_ip: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict:
    """Inspect Kali interfaces, routing table, DNS, tun0, and diagnostic snapshots."""
    try:
        return get_network_monitor(db, target_ip=target_ip)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Network monitor failed: {exc}") from exc


@router.post("/network/ping")
def network_ping(payload: PingRequest, db: Session = Depends(get_db)) -> dict:
    """Run an authorized ping connectivity test from Kali."""
    try:
        return ping_target(db, payload.target_ip, count=payload.count)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Ping failed: {exc}") from exc


@router.post("/network/port-check")
def network_port_check(payload: PortCheckRequest, db: Session = Depends(get_db)) -> dict:
    """Test TCP port availability from inside Kali."""
    try:
        return check_tcp_port(db, payload.target_ip, payload.port)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Port check failed: {exc}") from exc


@router.post("/network/traceroute")
def network_traceroute(payload: PingRequest, db: Session = Depends(get_db)) -> dict:
    """Run traceroute from inside Kali."""
    try:
        return traceroute_target(db, payload.target_ip)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Traceroute failed: {exc}") from exc
