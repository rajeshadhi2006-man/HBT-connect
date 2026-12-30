"""Cross-platform VirtualBox detection and safe VBoxManage inspection."""

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

if os.name == "nt":
    import winreg
else:
    winreg = None


_VM_LINE_RE = re.compile(r'^"(?P<name>.+)"\s+\{(?P<uuid>[0-9a-fA-F-]+)\}$')


@dataclass
class DetectedVM:
    vbox_uuid: str
    name: str
    state: str


def find_vboxmanage() -> Path | None:
    """Locate VBoxManage dynamically without hardcoding a single installation path."""
    in_path = shutil.which("VBoxManage") or shutil.which("VBoxManage.exe")
    if in_path:
        return Path(in_path)

    env_dir = os.environ.get("VBOX_MSI_INSTALL_PATH")
    if env_dir:
        candidate = Path(env_dir) / "VBoxManage.exe"
        if candidate.is_file():
            return candidate

    if winreg is not None:
        for reg_path in (r"SOFTWARE\Oracle\VirtualBox", r"SOFTWARE\WOW6432Node\Oracle\VirtualBox"):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, reg_path) as key:
                    install_dir, _ = winreg.QueryValueEx(key, "InstallDir")
                    candidate = Path(install_dir) / "VBoxManage.exe"
                    if candidate.is_file():
                        return candidate
            except OSError:
                continue

    fallback_dirs = [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Oracle" / "VirtualBox",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Oracle" / "VirtualBox",
        Path(r"D:\Apps\VirtualBox"),
    ]
    for directory in fallback_dirs:
        candidate = directory / ("VBoxManage.exe" if os.name == "nt" else "VBoxManage")
        if candidate.is_file():
            return candidate
    return None


def _run_vboxmanage(vboxmanage: Path, args: list[str], timeout: int = 10) -> tuple[int, str]:
    """Execute VBoxManage safely without shell invocation."""
    proc = subprocess.run(
        [str(vboxmanage), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        shell=False,
    )
    return proc.returncode, proc.stdout.strip()


def _parse_vm_list(output: str, state: str) -> dict[str, DetectedVM]:
    """Parse `VBoxManage list vms` output lines into a UUID-keyed mapping."""
    vms: dict[str, DetectedVM] = {}
    for raw_line in output.splitlines():
        line = raw_line.strip()
        match = _VM_LINE_RE.match(line)
        if match:
            uuid = match.group("uuid")
            vms[uuid] = DetectedVM(vbox_uuid=uuid, name=match.group("name"), state=state)
    return vms


def inspect_virtualbox() -> dict:
    """Return real VirtualBox installation status, version, and registered/running VMs."""
    vboxmanage = find_vboxmanage()
    if vboxmanage is None:
        return {
            "installed": False,
            "vboxmanage_path": None,
            "version": None,
            "vms": [],
            "running_count": 0,
        }

    version: str | None = None
    vms: list[DetectedVM] = []
    running_count = 0

    try:
        rc, ver_out = _run_vboxmanage(vboxmanage, ["--version"], timeout=5)
        if rc == 0 and ver_out:
            version = ver_out.splitlines()[0].strip()

        rc_all, all_out = _run_vboxmanage(vboxmanage, ["list", "vms"], timeout=10)
        rc_run, run_out = _run_vboxmanage(vboxmanage, ["list", "runningvms"], timeout=10)

        all_map = _parse_vm_list(all_out, "poweroff") if rc_all == 0 else {}
        run_map = _parse_vm_list(run_out, "running") if rc_run == 0 else {}

        for uuid, running_vm in run_map.items():
            if uuid in all_map:
                all_map[uuid].state = "running"
            else:
                all_map[uuid] = running_vm

        vms = list(all_map.values())
        running_count = len(run_map)
    except (subprocess.SubprocessError, OSError):
        pass

    return {
        "installed": True,
        "vboxmanage_path": str(vboxmanage),
        "version": version,
        "vms": vms,
        "running_count": running_count,
    }
