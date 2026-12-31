"""Quickstart state and Kali VM auto-suggestion tests."""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app
from app.services.auto_enum_service import build_next_steps_guide, parse_nmap_open_ports
from app.services.quickstart_service import suggest_kali_vm
from conftest import authenticated_client


def test_suggest_kali_vm_prefers_selected_or_kali_name():
    vms = [
        {"vbox_uuid": "111", "name": "Ubuntu-Test", "is_kali_selected": False},
        {"vbox_uuid": "222", "name": "kali-linux-2026.3-virtualbox-amd64", "is_kali_selected": False},
    ]
    assert suggest_kali_vm(vms)["vbox_uuid"] == "222"

    vms[0]["is_kali_selected"] = True
    assert suggest_kali_vm(vms)["vbox_uuid"] == "111"


def test_quickstart_state_endpoint():
    with authenticated_client(app) as client:
        res = client.get("/api/v1/quickstart/state")
        assert res.status_code == 200
        data = res.json()
        assert "vms" in data
        assert "ssh" in data
        assert "vpn_profiles" in data
        assert "windows_ovpn_files" in data


def test_autonomous_config_and_nmap_parser():
    sample_nmap = """
PORT    STATE SERVICE       VERSION
135/tcp open  msrpc         Microsoft Windows RPC
445/tcp open  microsoft-ds?
"""
    ports = parse_nmap_open_ports(sample_nmap)
    assert [p["port"] for p in ports] == [135, 445]

    with authenticated_client(app) as client:
        res_get = client.get("/api/v1/quickstart/autonomous")
        assert res_get.status_code == 200
        assert "auto_keepalive" in res_get.json()

        res_put = client.put(
            "/api/v1/quickstart/autonomous",
            json={"auto_keepalive": True, "auto_start_vm": True, "auto_reconnect_vpn": True},
        )
        assert res_put.status_code == 200
        assert res_put.json()["auto_keepalive"] is True

        # Auto-enumerate must require confirm=true
        bad_enum = client.post("/api/v1/targets/1/auto-enumerate", json={"confirm": False})
        assert bad_enum.status_code == 400
