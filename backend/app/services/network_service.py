"""Kali Linux network monitoring and diagnostic service."""

import ipaddress
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models.network_models import NetworkInterface
from app.services.audit_service import record_audit_log
from app.services.ssh_service import exec_kali_agent, get_selected_kali_vm


def validate_ip(ip_str: str) -> str:
    """Validate IPv4 or IPv6 address strictly."""
    return str(ipaddress.ip_address(ip_str.strip()))


def get_network_monitor(db: Session, target_ip: str | None = None) -> dict:
    """Fetch live Kali interfaces, routing table, DNS, and diagnostics via SSH + Kali agent."""
    vm = get_selected_kali_vm(db)
    if vm is None:
        raise ValueError("Select a Kali VM in Virtual Machine Manager before inspecting network status.")

    args = ["network-monitor"]
    if target_ip:
        args.extend(["--target-ip", validate_ip(target_ip)])

    snapshot, _ = exec_kali_agent(db, args, timeout=15)

    # Persist observed network interfaces for the selected VM
    db.execute(delete(NetworkInterface).where(NetworkInterface.vm_id == vm.id))
    gateway = snapshot.get("default_gateway")
    dns_servers = ", ".join(snapshot.get("dns", {}).get("nameservers", []))
    for iface in snapshot.get("interfaces", []):
        ipv4 = iface["ipv4"][0] if iface.get("ipv4") else None
        ipv6 = iface["ipv6"][0] if iface.get("ipv6") else None
        db.add(
            NetworkInterface(
                vm_id=vm.id,
                interface_name=iface.get("name", "unknown"),
                mac_address=iface.get("mac"),
                ipv4_address=ipv4,
                ipv6_address=ipv6,
                is_up=iface.get("state") == "up",
                gateway=gateway,
                dns_servers=dns_servers or None,
            )
        )
    db.commit()
    return snapshot


def ping_target(db: Session, target_ip: str, count: int = 2) -> dict:
    """Ping an IP address from inside Kali."""
    valid_ip = validate_ip(target_ip)
    safe_count = max(1, min(int(count), 5))
    result, _ = exec_kali_agent(db, ["ping", "--ip", valid_ip, "--count", str(safe_count)], timeout=12)
    record_audit_log(
        db,
        actor="operator",
        action="network_ping_check",
        resource_type="network",
        resource_id=valid_ip,
        status="success" if result.get("reachable") else "error",
        details=f"Ping {valid_ip}: reachable={result.get('reachable')}",
    )
    return result


def check_tcp_port(db: Session, target_ip: str, port: int) -> dict:
    """Test TCP port availability from inside Kali."""
    valid_ip = validate_ip(target_ip)
    if not (1 <= int(port) <= 65535):
        raise ValueError("Port must be between 1 and 65535.")
    result, _ = exec_kali_agent(db, ["port-check", "--ip", valid_ip, "--port", str(int(port))], timeout=8)
    record_audit_log(
        db,
        actor="operator",
        action="network_port_check",
        resource_type="network",
        resource_id=f"{valid_ip}:{port}",
        details=f"TCP probe {valid_ip}:{port} -> open={result.get('open')}",
    )
    return result


def traceroute_target(db: Session, target_ip: str, max_hops: int = 12) -> dict:
    """Run traceroute to a validated IP address from inside Kali."""
    valid_ip = validate_ip(target_ip)
    safe_hops = max(1, min(int(max_hops), 30))
    result, _ = exec_kali_agent(
        db, ["traceroute", "--ip", valid_ip, "--max-hops", str(safe_hops)], timeout=25
    )
    record_audit_log(
        db,
        actor="operator",
        action="network_traceroute",
        resource_type="network",
        resource_id=valid_ip,
        details=f"Traceroute {valid_ip} (max_hops={safe_hops})",
    )
    return result
