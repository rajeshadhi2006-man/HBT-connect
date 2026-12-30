"""Phase 2 API routes: VirtualBox VM management, SSH key orchestration, and Kali agent."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.vm_kali import (
    DetailedVirtualMachineInfo,
    KaliConnectionConfig,
    KaliConnectionUpdateRequest,
    KaliDeployResponse,
    SshBootstrapKeyRequest,
    SshKeyPairResponse,
    SshTestResponse,
    VmActionResponse,
    VmConfirmActionRequest,
    VmStartRequest,
)
from app.services.ssh_service import (
    bootstrap_ssh_key_with_password,
    deploy_kali_agent,
    ensure_ed25519_keypair,
    fetch_kali_status,
    get_kali_connection_info,
    save_kali_connection_info,
    test_ssh_connection,
)
from app.services.vbox_manager import (
    get_detailed_vms,
    restart_vm,
    select_kali_vm,
    shutdown_vm,
    start_vm,
)

router = APIRouter(prefix="/api/v1", tags=["virtualbox-kali"])


@router.get("/virtualbox/vms/detailed", response_model=list[DetailedVirtualMachineInfo])
def list_detailed_vms(db: Session = Depends(get_db)) -> list[DetailedVirtualMachineInfo]:
    """Inspect VirtualBox and return detailed VM configuration, adapters, and guest IPs."""
    return [DetailedVirtualMachineInfo(**item) for item in get_detailed_vms(db)]


@router.post("/virtualbox/vms/{vbox_uuid}/select", response_model=VmActionResponse)
def select_vm_endpoint(vbox_uuid: str, db: Session = Depends(get_db)) -> VmActionResponse:
    """Select which VirtualBox VM is the managed Kali Linux machine."""
    try:
        vm = select_kali_vm(db, vbox_uuid)
        return VmActionResponse(
            vbox_uuid=vm.vbox_uuid,
            action="select",
            state=vm.state,
            message=f"Selected '{vm.name}' as the active Kali Linux VM.",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/virtualbox/vms/{vbox_uuid}/start", response_model=VmActionResponse)
def start_vm_endpoint(
    vbox_uuid: str,
    payload: VmStartRequest,
    db: Session = Depends(get_db),
) -> VmActionResponse:
    """Start a VirtualBox VM in GUI or headless mode."""
    try:
        return VmActionResponse(**start_vm(db, vbox_uuid, mode=payload.mode))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/virtualbox/vms/{vbox_uuid}/shutdown", response_model=VmActionResponse)
def shutdown_vm_endpoint(
    vbox_uuid: str,
    payload: VmConfirmActionRequest,
    db: Session = Depends(get_db),
) -> VmActionResponse:
    """Gracefully shut down a running VirtualBox VM (requires confirmation)."""
    if not payload.confirm:
        raise HTTPException(
            status_code=400,
            detail="Confirmation required before shutting down a VirtualBox VM.",
        )
    try:
        return VmActionResponse(**shutdown_vm(db, vbox_uuid))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/virtualbox/vms/{vbox_uuid}/restart", response_model=VmActionResponse)
def restart_vm_endpoint(
    vbox_uuid: str,
    payload: VmConfirmActionRequest,
    db: Session = Depends(get_db),
) -> VmActionResponse:
    """Restart a running VirtualBox VM (requires confirmation)."""
    if not payload.confirm:
        raise HTTPException(
            status_code=400,
            detail="Confirmation required before restarting a VirtualBox VM.",
        )
    try:
        return VmActionResponse(**restart_vm(db, vbox_uuid))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/kali/connection", response_model=KaliConnectionConfig)
def get_kali_connection(db: Session = Depends(get_db)) -> KaliConnectionConfig:
    """Return non-secret SSH configuration for the selected Kali VM."""
    return KaliConnectionConfig(**get_kali_connection_info(db))


@router.put("/kali/connection", response_model=KaliConnectionConfig)
def update_kali_connection(
    payload: KaliConnectionUpdateRequest,
    db: Session = Depends(get_db),
) -> KaliConnectionConfig:
    """Save SSH host, port, username, and key path for the selected Kali VM."""
    try:
        info = save_kali_connection_info(
            db,
            ssh_host=payload.ssh_host,
            ssh_port=payload.ssh_port,
            ssh_username=payload.ssh_username,
            ssh_key_path=payload.ssh_key_path,
        )
        return KaliConnectionConfig(**info)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/kali/ssh/generate-key", response_model=SshKeyPairResponse)
def generate_ssh_key() -> SshKeyPairResponse:
    """Ensure local Ed25519 SSH keypair exists and return its public key."""
    key_path, pub_key = ensure_ed25519_keypair(overwrite=False)
    return SshKeyPairResponse(key_path=str(key_path), public_key=pub_key)


@router.post("/kali/ssh/bootstrap-key")
def bootstrap_ssh_key(
    payload: SshBootstrapKeyRequest,
    db: Session = Depends(get_db),
) -> dict:
    """One-time password auth to append the local Ed25519 public key on Kali (password never stored)."""
    try:
        return bootstrap_ssh_key_with_password(db, payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"SSH key bootstrap failed: {exc}") from exc


@router.post("/kali/ssh/test", response_model=SshTestResponse)
def test_kali_ssh(db: Session = Depends(get_db)) -> SshTestResponse:
    """Verify key-based SSH authentication to the selected Kali VM."""
    try:
        return SshTestResponse(**test_ssh_connection(db))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"SSH connection failed: {exc}") from exc


@router.post("/kali/agent/deploy", response_model=KaliDeployResponse)
def deploy_agent_endpoint(db: Session = Depends(get_db)) -> KaliDeployResponse:
    """Deploy Python Kali agent over authenticated SFTP and verify health."""
    try:
        return KaliDeployResponse(**deploy_kali_agent(db))
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Kali agent deployment failed: {exc}") from exc


@router.get("/kali/status")
def get_kali_live_status(db: Session = Depends(get_db)) -> dict:
    """Query live Kali Linux health and network status via SSH + Kali agent."""
    try:
        return fetch_kali_status(db)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to query Kali agent: {exc}") from exc
