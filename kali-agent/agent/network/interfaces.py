"""Linux network interface, routing, DNS, and connectivity diagnostics."""

import json
import shutil
import socket
import subprocess
from pathlib import Path

from agent.security.validator import validate_ip_address, validate_port


def _run_cmd(args: list[str], timeout: int = 8) -> tuple[int, str, str]:
    proc = subprocess.run(
        args,
        capture_output=True,
        text=True,
        timeout=timeout,
        shell=False,
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def get_interfaces() -> list[dict]:
    """Read real Linux network interfaces using `ip -j addr`."""
    rc, out, _ = _run_cmd(["ip", "-j", "addr"])
    if rc != 0 or not out:
        return []

    try:
        raw_ifaces = json.loads(out)
    except json.JSONDecodeError:
        return []

    interfaces: list[dict] = []
    for item in raw_ifaces:
        ipv4_list = []
        ipv6_list = []
        for addr_info in item.get("addr_info", []):
            family = addr_info.get("family")
            local = addr_info.get("local")
            prefix = addr_info.get("prefixlen")
            if not local:
                continue
            formatted = f"{local}/{prefix}" if prefix is not None else local
            if family == "inet":
                ipv4_list.append(formatted)
            elif family == "inet6":
                ipv6_list.append(formatted)

        interfaces.append(
            {
                "name": item.get("ifname", "unknown"),
                "state": str(item.get("operstate", "UNKNOWN")).lower(),
                "mac": item.get("address"),
                "mtu": item.get("mtu"),
                "ipv4": ipv4_list,
                "ipv6": ipv6_list,
            }
        )
    return interfaces


def get_default_gateway() -> str | None:
    """Return the default IPv4 gateway from `ip -j route show default`."""
    rc, out, _ = _run_cmd(["ip", "-j", "route", "show", "default"])
    if rc != 0 or not out:
        return None
    try:
        routes = json.loads(out)
        if routes and isinstance(routes, list):
            return routes[0].get("gateway")
    except json.JSONDecodeError:
        return None
    return None


def get_routing_table() -> list[dict]:
    """Return structured IPv4 routing entries via `ip -j route`."""
    rc, out, _ = _run_cmd(["ip", "-j", "route"])
    if rc != 0 or not out:
        return []
    try:
        raw = json.loads(out)
        return [
            {
                "dst": entry.get("dst", ""),
                "gateway": entry.get("gateway"),
                "dev": entry.get("dev", ""),
                "protocol": entry.get("protocol"),
                "metric": entry.get("metric"),
            }
            for entry in raw
            if isinstance(entry, dict)
        ]
    except json.JSONDecodeError:
        return []


def get_dns_info() -> dict:
    """Inspect /etc/resolv.conf nameservers and test live DNS resolution."""
    nameservers: list[str] = []
    try:
        for line in Path("/etc/resolv.conf").read_text(encoding="utf-8", errors="ignore").splitlines():
            stripped = line.strip()
            if stripped.startswith("nameserver"):
                parts = stripped.split()
                if len(parts) >= 2:
                    nameservers.append(parts[1])
    except OSError:
        pass

    dns_ok = False
    resolved_sample = None
    try:
        resolved_sample = socket.gethostbyname("app.hackthebox.com")
        dns_ok = True
    except OSError:
        try:
            resolved_sample = socket.gethostbyname("cloudflare.com")
            dns_ok = True
        except OSError:
            dns_ok = False

    return {
        "nameservers": nameservers,
        "resolution_working": dns_ok,
        "sample_resolution": resolved_sample,
    }


def check_internet_connectivity() -> bool:
    """Verify outbound TCP connectivity from Kali."""
    for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53)):
        try:
            with socket.create_connection((host, port), timeout=1.5):
                return True
        except OSError:
            continue
    return False


def get_tun0_summary(interfaces: list[dict] | None = None) -> dict:
    """Inspect tun0 interface and OpenVPN process status."""
    ifaces = interfaces if interfaces is not None else get_interfaces()
    tun0 = next((i for i in ifaces if i["name"] == "tun0"), None)
    vpn_ip = None
    if tun0 and tun0["ipv4"]:
        vpn_ip = tun0["ipv4"][0].split("/")[0]

    rc_pgrep, pgrep_out, _ = _run_cmd(["pgrep", "-a", "openvpn"])
    pids = []
    if rc_pgrep == 0 and pgrep_out:
        for line in pgrep_out.splitlines():
            parts = line.strip().split(maxsplit=1)
            if parts and parts[0].isdigit():
                pids.append(int(parts[0]))

    return {
        "tun0_present": tun0 is not None,
        "tun0_state": tun0["state"] if tun0 else "not_detected",
        "vpn_ip": vpn_ip,
        "openvpn_running": len(pids) > 0,
        "openvpn_pids": pids,
    }


def collect_network_snapshot(target_ip: str | None = None) -> dict:
    """Gather comprehensive Kali network monitor data using safe diagnostic tools."""
    interfaces = get_interfaces()
    routes = get_routing_table()
    dns = get_dns_info()

    _, ip_link_out, _ = _run_cmd(["ip", "-brief", "link"])
    nmcli_out = ""
    if shutil.which("nmcli"):
        _, nmcli_out, _ = _run_cmd(["nmcli", "connection", "show"])
    _, ss_out, _ = _run_cmd(["ss", "-tuln"])

    target_reachability = None
    if target_ip:
        target_reachability = ping_host(target_ip)

    return {
        "interfaces": interfaces,
        "default_gateway": get_default_gateway(),
        "routes": routes,
        "dns": dns,
        "internet_connectivity": check_internet_connectivity(),
        "tun0": get_tun0_summary(interfaces),
        "target_reachability": target_reachability,
        "diagnostics": {
            "ip_link": ip_link_out,
            "nmcli_connections": nmcli_out,
            "listening_sockets": ss_out,
        },
    }


def ping_host(ip: str, count: int = 2) -> dict:
    """Ping a validated IP address safely via shell=False."""
    valid_ip = validate_ip_address(ip)
    safe_count = max(1, min(int(count), 5))
    rc, out, err = _run_cmd(["ping", "-c", str(safe_count), "-W", "2", valid_ip], timeout=10)
    return {
        "target": valid_ip,
        "reachable": rc == 0,
        "output": out or err,
    }


def traceroute_host(ip: str, max_hops: int = 12) -> dict:
    """Trace route to a validated IP address safely from Kali."""
    valid_ip = validate_ip_address(ip)
    safe_hops = max(1, min(int(max_hops), 30))
    if shutil.which("traceroute"):
        rc, out, err = _run_cmd(
            ["traceroute", "-n", "-m", str(safe_hops), "-w", "2", valid_ip], timeout=20
        )
    elif shutil.which("tracepath"):
        rc, out, err = _run_cmd(["tracepath", "-n", "-m", str(safe_hops), valid_ip], timeout=20)
    else:
        return {
            "target": valid_ip,
            "completed": False,
            "output": "Neither traceroute nor tracepath is installed on Kali.",
        }
    return {
        "target": valid_ip,
        "completed": rc == 0,
        "output": out or err,
    }


def check_tcp_port(ip: str, port: int, timeout: float = 2.0) -> dict:
    """Check whether a TCP port is reachable from Kali."""
    valid_ip = validate_ip_address(ip)
    valid_port = validate_port(port)
    try:
        with socket.create_connection((valid_ip, valid_port), timeout=timeout):
            return {"target": valid_ip, "port": valid_port, "open": True}
    except OSError as exc:
        return {"target": valid_ip, "port": valid_port, "open": False, "error": str(exc)}
