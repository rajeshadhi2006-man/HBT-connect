"""JSON CLI entrypoint executed on Kali Linux by the Windows backend over SSH."""

import argparse
import json
import sys
from datetime import datetime, timezone

from agent.network.interfaces import (
    check_tcp_port,
    collect_network_snapshot,
    get_default_gateway,
    get_interfaces,
    get_tun0_summary,
    ping_host,
    traceroute_host,
)
from agent.recon.runner import run_recon_command
from agent.system_health import collect_system_health
from agent.vpn.manager import connect_vpn, disconnect_vpn, get_vpn_logs, get_vpn_status


def build_status_payload() -> dict:
    """Collect real Kali health, network interfaces, and OpenVPN/tun0 state."""
    interfaces = get_interfaces()
    primary_ip = None
    for iface in interfaces:
        if iface["name"] not in {"lo", "tun0"} and iface["ipv4"] and iface["state"] == "up":
            primary_ip = iface["ipv4"][0].split("/")[0]
            break

    return {
        "agent_version": "0.3.0",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "health": collect_system_health(),
        "primary_ip": primary_ip,
        "default_gateway": get_default_gateway(),
        "interfaces": interfaces,
        "vpn": get_tun0_summary(interfaces),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="htb-connect-agent")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="Return system health and network status JSON")
    sub.add_parser("interfaces", help="Return Linux network interfaces JSON")
    sub.add_parser("health", help="Return system health JSON")

    net_p = sub.add_parser("network-monitor", help="Return full network diagnostics JSON")
    net_p.add_argument("--target-ip", default=None)

    ping_p = sub.add_parser("ping", help="Ping a validated IP address")
    ping_p.add_argument("--ip", required=True)
    ping_p.add_argument("--count", type=int, default=2)

    trace_p = sub.add_parser("traceroute", help="Traceroute to a validated IP address")
    trace_p.add_argument("--ip", required=True)
    trace_p.add_argument("--max-hops", type=int, default=12)

    port_p = sub.add_parser("port-check", help="Check TCP port availability")
    port_p.add_argument("--ip", required=True)
    port_p.add_argument("--port", type=int, required=True)

    vpn_conn = sub.add_parser("vpn-connect", help="Connect OpenVPN using uploaded .ovpn file")
    vpn_conn.add_argument("--profile", required=True)
    vpn_conn.add_argument("--wait", type=int, default=8)

    sub.add_parser("vpn-disconnect", help="Disconnect active OpenVPN process")
    sub.add_parser("vpn-status", help="Inspect OpenVPN and tun0 state")

    vpn_logs = sub.add_parser("vpn-logs", help="Return secret-redacted OpenVPN log tail")
    vpn_logs.add_argument("--lines", type=int, default=80)

    recon_p = sub.add_parser("recon", help="Execute an authorized reconnaissance profile")
    recon_p.add_argument("--profile", required=True)
    recon_p.add_argument("--target-ip", required=True)
    recon_p.add_argument("--ports", default=None)
    recon_p.add_argument("--timeout", type=int, default=120)

    args = parser.parse_args(argv)

    if args.command == "status":
        result = build_status_payload()
    elif args.command == "interfaces":
        result = {"interfaces": get_interfaces(), "default_gateway": get_default_gateway()}
    elif args.command == "health":
        result = collect_system_health()
    elif args.command == "network-monitor":
        result = collect_network_snapshot(target_ip=args.target_ip)
    elif args.command == "ping":
        result = ping_host(args.ip, count=args.count)
    elif args.command == "traceroute":
        result = traceroute_host(args.ip, max_hops=args.max_hops)
    elif args.command == "port-check":
        result = check_tcp_port(args.ip, args.port)
    elif args.command == "vpn-connect":
        result = connect_vpn(args.profile, wait_seconds=args.wait)
    elif args.command == "vpn-disconnect":
        result = disconnect_vpn()
    elif args.command == "vpn-status":
        result = get_vpn_status()
    elif args.command == "vpn-logs":
        result = get_vpn_logs(tail_lines=args.lines)
    elif args.command == "recon":
        result = run_recon_command(
            profile=args.profile,
            target_ip=args.target_ip,
            ports=args.ports,
            timeout_seconds=args.timeout,
        )
    else:
        return 2

    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
