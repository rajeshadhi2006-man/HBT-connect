"""Quickstart state and Kali VM auto-suggestion tests."""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app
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
