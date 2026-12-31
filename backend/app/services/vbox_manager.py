"""VirtualBox VM inspection, selection, and lifecycle management via VBoxManage."""

import re
import subprocess
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.core_models import VirtualMachine
from app.services.audit_service import record_audit_log
from app.services.vbox_detector import _run_vboxmanage, find_vboxmanage, inspect_virtualbox

_UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_GUEST_IP_PROP_RE = re.compile(
    r"/VirtualBox/GuestInfo/Net/\d+/V4/IP\s*(?:=|,\s*value:)\s*'?([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+)'?"
)


def validate_vm_uuid(vbox_uuid: str) -> str:
    """Ensure UUID matches strict canonical UUID format before passing to VBoxManage."""
    cleaned = vbox_uuid.strip().strip("{}")
    if not _UUID_RE.match(cleaned):
        raise ValueError(f"Invalid VirtualBox VM UUID: {vbox_uuid!r}")
    return cleaned


def _parse_machine_readable(output: str) -> dict[str, str]:
    """Parse VBoxManage showvminfo --machinereadable key=value pairs."""
    parsed: dict[str, str] = {}
    for line in output.splitlines():
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip().strip('"')
        val = val.strip().strip('"')
        parsed[key] = val
    return parsed


def _extract_network_adapters(info: dict[str, str]) -> list[dict]:
    """Extract configured VirtualBox NIC slots (1-4) and NAT port forwarding rules."""
    adapters: list[dict] = []
    nat_rules: list[str] = []
    for k, v in info.items():
        if k.startswith("Forwarding("):
            nat_rules.append(v)

    for slot in range(1, 5):
        nic_type = info.get(f"nic{slot}")
        if not nic_type or nic_type == "none":
            continue
        adapter_entry = {
            "slot": slot,
            "mode": nic_type,
            "hardware": info.get(f"nictype{slot}"),
            "mac": info.get(f"macaddress{slot}"),
            "cable_connected": info.get(f"cableconnected{slot}", "on") == "on",
            "attachment": info.get(f"bridgeadapter{slot}")
            or info.get(f"hostonlyadapter{slot}")
            or info.get(f"intnet{slot}")
            or info.get(f"natnet{slot}"),
            "nat_forwards": nat_rules if nic_type == "nat" else [],
        }
        adapters.append(adapter_entry)
    return adapters


def _extract_guest_ips(vboxmanage: Path, vm_uuid: str) -> list[str]:
    """Read guest IPs reported by VirtualBox Guest Additions if available."""
    try:
        rc, out = _run_vboxmanage(vboxmanage, ["guestproperty", "enumerate", vm_uuid], timeout=5)
        if rc != 0 or not out:
            return []
        ips = []
        for match in _GUEST_IP_PROP_RE.finditer(out):
            ip = match.group(1)
            if ip and not ip.startswith("127.") and ip not in ips:
                ips.append(ip)
        return ips
    except (subprocess.SubprocessError, OSError):
        return []


def get_detailed_vms(db: Session) -> list[dict]:
    """Inspect VirtualBox and return detailed configuration for every registered VM."""
    vbox_raw = inspect_virtualbox()
    vboxmanage_str = vbox_raw["vboxmanage_path"]
    vboxmanage = Path(vboxmanage_str) if vboxmanage_str else None

    existing_by_uuid = {
        vm.vbox_uuid: vm for vm in db.scalars(select(VirtualMachine)).all()
    }

    detailed_list: list[dict] = []
    for dvm in vbox_raw["vms"]:
        vm_record = existing_by_uuid.get(dvm.vbox_uuid)
        if vm_record is None:
            vm_record = VirtualMachine(
                vbox_uuid=dvm.vbox_uuid,
                name=dvm.name,
                state=dvm.state,
                is_kali_selected=False,
            )
            db.add(vm_record)
            db.flush()

        info: dict[str, str] = {}
        adapters: list[dict] = []
        guest_ips: list[str] = []

        if vboxmanage and dvm.name != "<inaccessible>":
            try:
                rc, raw_info = _run_vboxmanage(
                    vboxmanage, ["showvminfo", dvm.vbox_uuid, "--machinereadable"], timeout=10
                )
                if rc == 0 and raw_info:
                    info = _parse_machine_readable(raw_info)
                    adapters = _extract_network_adapters(info)
            except (subprocess.SubprocessError, OSError):
                pass

            if dvm.state == "running":
                guest_ips = _extract_guest_ips(vboxmanage, dvm.vbox_uuid)

        vm_state = info.get("VMState", dvm.state).lower()
        os_type = info.get("ostype")
        memory_mb = int(info["memory"]) if info.get("memory", "").isdigit() else vm_record.memory_mb
        cpus = int(info["cpus"]) if info.get("cpus", "").isdigit() else vm_record.cpus
        primary_net_mode = adapters[0]["mode"] if adapters else vm_record.network_mode
        detected_ip = guest_ips[0] if guest_ips else vm_record.guest_ip

        vm_record.name = dvm.name
        vm_record.state = vm_state
        vm_record.os_type = os_type or vm_record.os_type
        vm_record.memory_mb = memory_mb
        vm_record.cpus = cpus
        vm_record.network_mode = primary_net_mode
        if guest_ips:
            vm_record.guest_ip = guest_ips[0]

        detailed_list.append(
            {
                "vbox_uuid": vm_record.vbox_uuid,
                "name": vm_record.name,
                "state": vm_record.state,
                "os_type": vm_record.os_type,
                "memory_mb": vm_record.memory_mb,
                "cpus": vm_record.cpus,
                "network_mode": vm_record.network_mode,
                "network_adapters": adapters,
                "guest_ips": guest_ips,
                "guest_ip": detected_ip,
                "ssh_port": vm_record.ssh_port,
                "ssh_username": vm_record.ssh_username,
                "is_kali_selected": vm_record.is_kali_selected,
            }
        )

    db.commit()
    detailed_list.sort(key=lambda item: (not item["is_kali_selected"], item["name"].lower()))
    return detailed_list


def select_kali_vm(db: Session, vbox_uuid: str) -> VirtualMachine:
    """Mark one detected VirtualBox VM as the active Kali VM."""
    clean_uuid = validate_vm_uuid(vbox_uuid)
    get_detailed_vms(db)

    target = db.scalar(select(VirtualMachine).where(VirtualMachine.vbox_uuid == clean_uuid))
    if target is None:
        raise ValueError(f"VM with UUID {clean_uuid} was not found.")
    if target.name == "<inaccessible>":
        raise ValueError("Cannot select an inaccessible VirtualBox VM.")

    for vm in db.scalars(select(VirtualMachine)).all():
        vm.is_kali_selected = vm.vbox_uuid == clean_uuid
    db.commit()
    db.refresh(target)

    record_audit_log(
        db,
        actor="operator",
        action="kali_vm_selected",
        resource_type="virtual_machine",
        resource_id=target.vbox_uuid,
        details=f"Selected Kali VM: {target.name}",
    )
    return target


def _require_vbox_and_vm(db: Session, vbox_uuid: str) -> tuple[Path, VirtualMachine]:
    clean_uuid = validate_vm_uuid(vbox_uuid)
    vboxmanage = find_vboxmanage()
    if vboxmanage is None:
        raise RuntimeError("VirtualBox VBoxManage was not found on this host.")

    vm = db.scalar(select(VirtualMachine).where(VirtualMachine.vbox_uuid == clean_uuid))
    if vm is None:
        get_detailed_vms(db)
        vm = db.scalar(select(VirtualMachine).where(VirtualMachine.vbox_uuid == clean_uuid))
    if vm is None:
        raise ValueError(f"VM with UUID {clean_uuid} was not found.")
    return vboxmanage, vm


def start_vm(db: Session, vbox_uuid: str, mode: str = "gui") -> dict:
    """Start the specified VirtualBox VM in gui or headless mode."""
    if mode not in {"gui", "headless"}:
        raise ValueError("Start mode must be 'gui' or 'headless'.")

    vboxmanage, vm = _require_vbox_and_vm(db, vbox_uuid)
    rc_run, run_out = _run_vboxmanage(vboxmanage, ["list", "runningvms"], timeout=10)
    if rc_run == 0 and vm.vbox_uuid.lower() in run_out.lower():
        vm.state = "running"
        db.commit()
        return {"vbox_uuid": vm.vbox_uuid, "action": "start", "state": "running", "message": "VM is already running."}

    proc = subprocess.run(
        [str(vboxmanage), "startvm", vm.vbox_uuid, "--type", mode],
        capture_output=True,
        text=True,
        timeout=30,
        shell=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip() or "VBoxManage startvm failed."
        record_audit_log(
            db,
            actor="operator",
            action="vm_start_failed",
            resource_type="virtual_machine",
            resource_id=vm.vbox_uuid,
            status="error",
            details=err,
        )
        raise RuntimeError(err)

    vm.state = "running"
    db.commit()
    record_audit_log(
        db,
        actor="operator",
        action="vm_started",
        resource_type="virtual_machine",
        resource_id=vm.vbox_uuid,
        details=f"Started VM {vm.name} ({mode})",
    )
    return {"vbox_uuid": vm.vbox_uuid, "action": "start", "state": "running", "message": f"Started {vm.name} ({mode})."}


def shutdown_vm(db: Session, vbox_uuid: str) -> dict:
    """Send a graceful ACPI power button signal to the running VirtualBox VM."""
    vboxmanage, vm = _require_vbox_and_vm(db, vbox_uuid)
    proc = subprocess.run(
        [str(vboxmanage), "controlvm", vm.vbox_uuid, "acpipowerbutton"],
        capture_output=True,
        text=True,
        timeout=15,
        shell=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip() or "VBoxManage acpipowerbutton failed."
        record_audit_log(
            db,
            actor="operator",
            action="vm_shutdown_failed",
            resource_type="virtual_machine",
            resource_id=vm.vbox_uuid,
            status="error",
            details=err,
        )
        raise RuntimeError(err)

    vm.state = "stopping"
    db.commit()
    record_audit_log(
        db,
        actor="operator",
        action="vm_shutdown_requested",
        resource_type="virtual_machine",
        resource_id=vm.vbox_uuid,
        details=f"Sent graceful ACPI shutdown to {vm.name}",
    )
    return {"vbox_uuid": vm.vbox_uuid, "action": "shutdown", "state": "stopping", "message": f"Sent graceful ACPI shutdown to {vm.name}."}


def restart_vm(db: Session, vbox_uuid: str) -> dict:
    """Restart the running VirtualBox VM via VBoxManage reset."""
    vboxmanage, vm = _require_vbox_and_vm(db, vbox_uuid)
    proc = subprocess.run(
        [str(vboxmanage), "controlvm", vm.vbox_uuid, "reset"],
        capture_output=True,
        text=True,
        timeout=15,
        shell=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip() or "VBoxManage reset failed."
        record_audit_log(
            db,
            actor="operator",
            action="vm_restart_failed",
            resource_type="virtual_machine",
            resource_id=vm.vbox_uuid,
            status="error",
            details=err,
        )
        raise RuntimeError(err)

    record_audit_log(
        db,
        actor="operator",
        action="vm_restarted",
        resource_type="virtual_machine",
        resource_id=vm.vbox_uuid,
        details=f"Restarted VM {vm.name}",
    )
    return {"vbox_uuid": vm.vbox_uuid, "action": "restart", "state": "running", "message": f"Restarted {vm.name}."}
