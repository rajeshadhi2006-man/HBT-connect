"""Phase 2 tests: VirtualBox parsing/validation, confirmation guards, SSH keygen, and Kali agent."""

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
KALI_AGENT_DIR = ROOT_DIR / "kali-agent"
for p in (BACKEND_DIR, KALI_AGENT_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from agent.security.validator import validate_interface_name, validate_ip_address, validate_port
from app.main import app
from conftest import authenticated_client
from app.services.vbox_manager import (
    _GUEST_IP_PROP_RE,
    _extract_network_adapters,
    _parse_machine_readable,
    validate_vm_uuid,
)


def test_validate_vm_uuid_rejects_injection():
    valid = validate_vm_uuid("{2d792251-94c7-41f0-95e5-5ebf008983b2}")
    assert valid == "2d792251-94c7-41f0-95e5-5ebf008983b2"

    for bad in ("kali; rm -rf /", "not-a-uuid", "2d792251-94c7-41f0-95e5-5ebf008983b2 && calc"):
        with pytest.raises(ValueError):
            validate_vm_uuid(bad)


def test_parse_machine_readable_and_adapters():
    raw = """
name="kali-linux-2026.3-virtualbox-amd64"
ostype="Debian_64"
VMState="running"
memory=4096
cpus=2
nic1="nat"
nictype1="82540EM"
macaddress1="080027ABCDEF"
cableconnected1="on"
Forwarding(0)="ssh,tcp,,2222,,22"
nic2="hostonly"
hostonlyadapter2="VirtualBox Host-Only Ethernet Adapter"
"""
    info = _parse_machine_readable(raw)
    assert info["VMState"] == "running"
    assert info["memory"] == "4096"

    adapters = _extract_network_adapters(info)
    assert len(adapters) == 2
    assert adapters[0]["mode"] == "nat"
    assert adapters[0]["nat_forwards"] == ["ssh,tcp,,2222,,22"]
    assert adapters[1]["mode"] == "hostonly"
    assert adapters[1]["attachment"] == "VirtualBox Host-Only Ethernet Adapter"

    prop_out = "/VirtualBox/GuestInfo/Net/0/V4/IP = '10.181.107.99' @ 2026-12-30T15:38:55Z"
    match = _GUEST_IP_PROP_RE.search(prop_out)
    assert match is not None and match.group(1) == "10.181.107.99"


def test_power_actions_require_confirmation():
    with authenticated_client(app) as client:
        uuid = "2d792251-94c7-41f0-95e5-5ebf008983b2"
        res_shut = client.post(f"/api/v1/virtualbox/vms/{uuid}/shutdown", json={"confirm": False})
        assert res_shut.status_code == 400
        assert "Confirmation required" in res_shut.json()["detail"]

        res_rst = client.post(f"/api/v1/virtualbox/vms/{uuid}/restart", json={"confirm": False})
        assert res_rst.status_code == 400
        assert "Confirmation required" in res_rst.json()["detail"]


def test_ssh_keygen_does_not_expose_private_key():
    import paramiko

    with authenticated_client(app) as client:
        res = client.post("/api/v1/kali/ssh/generate-key")
        assert res.status_code == 200
        data = res.json()
        assert data["public_key"].startswith("ssh-ed25519 ")
        assert "PRIVATE KEY" not in data["public_key"]
        assert Path(data["key_path"]).is_file()
        loaded = paramiko.Ed25519Key.from_private_key_file(data["key_path"])
        assert loaded.get_name() == "ssh-ed25519"


def test_detailed_vms_endpoint():
    with authenticated_client(app) as client:
        res = client.get("/api/v1/virtualbox/vms/detailed")
        assert res.status_code == 200
        vms = res.json()
        assert isinstance(vms, list)
        if vms:
            assert "vbox_uuid" in vms[0]
            assert "network_adapters" in vms[0]


def test_kali_agent_validators():
    assert validate_interface_name("tun0") == "tun0"
    assert validate_ip_address("10.10.14.5") == "10.10.14.5"
    assert validate_port(2222) == 2222

    with pytest.raises(ValueError):
        validate_interface_name("eth0;id")
    with pytest.raises(ValueError):
        validate_ip_address("999.999.1.1")
    with pytest.raises(ValueError):
        validate_port(70000)
