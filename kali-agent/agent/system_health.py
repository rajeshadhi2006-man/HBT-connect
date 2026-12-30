"""Stdlib-only Kali Linux system health collector (no external pip dependencies required)."""

import os
import platform
import shutil
import socket
import time
from pathlib import Path


def _read_proc_meminfo() -> dict:
    mem_total_kb = 0
    mem_avail_kb = 0
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                mem_total_kb = int(line.split()[1])
            elif line.startswith("MemAvailable:"):
                mem_avail_kb = int(line.split()[1])
    except OSError:
        pass
    used_kb = max(mem_total_kb - mem_avail_kb, 0)
    ram_percent = round((used_kb / mem_total_kb) * 100, 1) if mem_total_kb else 0.0
    return {
        "ram_total_mb": round(mem_total_kb / 1024, 1),
        "ram_used_mb": round(used_kb / 1024, 1),
        "ram_percent": ram_percent,
    }


def _read_cpu_percent(sample_interval: float = 0.15) -> float:
    """Measure real CPU utilization across two /proc/stat samples."""
    def read_totals() -> tuple[int, int]:
        line = Path("/proc/stat").read_text(encoding="utf-8").splitlines()[0]
        parts = [int(x) for x in line.split()[1:]]
        idle = parts[3] + (parts[4] if len(parts) > 4 else 0)
        return sum(parts), idle

    try:
        t1, i1 = read_totals()
        time.sleep(sample_interval)
        t2, i2 = read_totals()
        total_delta = t2 - t1
        idle_delta = i2 - i1
        if total_delta <= 0:
            return 0.0
        return round((1.0 - (idle_delta / total_delta)) * 100.0, 1)
    except (OSError, ValueError, IndexError):
        return 0.0


def _read_uptime_seconds() -> int:
    try:
        raw = Path("/proc/uptime").read_text(encoding="utf-8").split()[0]
        return int(float(raw))
    except (OSError, ValueError, IndexError):
        return 0


def _read_os_pretty_name() -> str:
    try:
        for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
            if line.startswith("PRETTY_NAME="):
                return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return f"{platform.system()} {platform.release()}"


def collect_system_health() -> dict:
    """Return real Kali Linux CPU, RAM, disk, OS, uptime, and tool availability."""
    mem = _read_proc_meminfo()
    disk = shutil.disk_usage("/")
    load_1, load_5, load_15 = os.getloadavg() if hasattr(os, "getloadavg") else (0.0, 0.0, 0.0)
    tools = {
        tool: shutil.which(tool) is not None
        for tool in ("openvpn", "nmap", "smbclient", "ss", "nc", "ip")
    }
    return {
        "hostname": socket.gethostname(),
        "os_name": _read_os_pretty_name(),
        "kernel": platform.release(),
        "arch": platform.machine(),
        "uptime_seconds": _read_uptime_seconds(),
        "cpu_percent": _read_cpu_percent(),
        "load_avg": [round(load_1, 2), round(load_5, 2), round(load_15, 2)],
        **mem,
        "disk_total_gb": round(disk.total / (1024**3), 2),
        "disk_used_gb": round(disk.used / (1024**3), 2),
        "disk_percent": round((disk.used / disk.total) * 100, 1) if disk.total else 0.0,
        "tools_available": tools,
    }
