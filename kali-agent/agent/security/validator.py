"""Input validation and command safety helpers for the Kali Linux agent."""

import ipaddress
import re

_IFACE_RE = re.compile(r"^[a-zA-Z0-9_.-]{1,32}$")


def validate_interface_name(name: str) -> str:
    """Validate a Linux network interface name."""
    if not _IFACE_RE.match(name):
        raise ValueError(f"Invalid network interface name: {name!r}")
    return name


def validate_ip_address(ip: str) -> str:
    """Validate an IPv4 or IPv6 address."""
    parsed = ipaddress.ip_address(ip.strip())
    return str(parsed)


def validate_port(port: int) -> int:
    """Validate TCP/UDP port range."""
    if not (1 <= int(port) <= 65535):
        raise ValueError(f"Invalid port: {port}")
    return int(port)
