"""Phase 3 tests: encrypted .ovpn vault, directive sanitization, log redaction, and network validation."""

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

from agent.network.interfaces import traceroute_host
from agent.vpn import manager as vpn_mgr
from agent.vpn.manager import _detect_log_errors, redact_vpn_log, validate_profile_filename
from app.main import app
from conftest import authenticated_client
from app.services.network_service import validate_ip
from app.services.vpn_service import VPN_PROFILES_DIR, validate_ovpn_content

SAMPLE_OVPN = """client
dev tun
proto udp
remote edge-eu-free-1.hackthebox.eu 1337
resolv-retry infinite
nobind
<key>
-----BEGIN PRIVATE KEY-----
SECRETKEYDATA123
-----END PRIVATE KEY-----
</key>
"""


def test_ovpn_validation_blocks_script_hooks():
    endpoint = validate_ovpn_content(SAMPLE_OVPN)
    assert endpoint == "edge-eu-free-1.hackthebox.eu:1337"

    malicious = SAMPLE_OVPN + "\nscript-security 2\nup /tmp/evil.sh\n"
    with pytest.raises(ValueError, match="Blocked unsafe"):
        validate_ovpn_content(malicious)

    with pytest.raises(ValueError):
        validate_ovpn_content("not an openvpn file")


def test_vpn_profile_encrypted_import_list_and_delete():
    with authenticated_client(app) as client:
        res_imp = client.post(
            "/api/v1/vpn/profiles",
            json={"name": "test_htb_profile", "content": SAMPLE_OVPN},
        )
        assert res_imp.status_code == 200
        meta = res_imp.json()
        assert meta["name"] == "test_htb_profile.ovpn"
        assert meta["remote_endpoint"] == "edge-eu-free-1.hackthebox.eu:1337"

        # Encrypted file on disk must not contain plaintext private key
        enc_path = VPN_PROFILES_DIR / "test_htb_profile.ovpn.enc"
        assert enc_path.is_file()
        assert b"SECRETKEYDATA123" not in enc_path.read_bytes()

        # List endpoint must never return key/cert content
        res_list = client.get("/api/v1/vpn/profiles")
        assert res_list.status_code == 200
        assert "SECRETKEYDATA123" not in res_list.text

        # Delete without confirm must fail
        res_no_conf = client.delete("/api/v1/vpn/profiles/test_htb_profile.ovpn")
        assert res_no_conf.status_code == 400

        # Delete with confirm succeeds
        res_del = client.delete("/api/v1/vpn/profiles/test_htb_profile.ovpn?confirm=true")
        assert res_del.status_code == 200
        assert not enc_path.is_file()


def test_vpn_log_redaction_and_error_detection():
    raw_log = (
        "2026-12-30 AUTH: Received control message: AUTH_FAILED\n"
        "password=mysecretpass\n"
        "-----BEGIN PRIVATE KEY-----\nTOPSECRET\n-----END PRIVATE KEY-----\n"
        "-----BEGIN CERTIFICATE-----\nCERTBODY\n-----END CERTIFICATE-----\n"
    )
    cleaned = redact_vpn_log(raw_log)
    assert "mysecretpass" not in cleaned
    assert "TOPSECRET" not in cleaned
    assert "CERTBODY" not in cleaned
    assert _detect_log_errors(cleaned) is not None


def test_profile_filename_and_ip_validation():
    assert validate_profile_filename("lab_htb.ovpn") == "lab_htb.ovpn"
    with pytest.raises(ValueError):
        validate_profile_filename("../../etc/passwd")
    with pytest.raises(ValueError):
        validate_profile_filename("bad;name.ovpn")

    assert validate_ip("10.129.1.15") == "10.129.1.15"
    with pytest.raises(ValueError):
        validate_ip("10.129.1.15; id")
    with pytest.raises(ValueError):
        traceroute_host("10.129.1.15 && id")


def test_connect_vpn_recreates_user_owned_log_and_pid(tmp_path, monkeypatch):
    ovpn_dir = tmp_path / "ovpn"
    run_dir = tmp_path / "run"
    ovpn_dir.mkdir()
    run_dir.mkdir()
    (ovpn_dir / "lab.ovpn").write_text("client\ndev tun\nremote 1.2.3.4 1194\n", encoding="utf-8")

    log_file = run_dir / "openvpn.log"
    pid_file = run_dir / "openvpn.pid"
    log_file.write_text("stale root log", encoding="utf-8")

    monkeypatch.setattr(vpn_mgr, "OVPN_DIR", ovpn_dir)
    monkeypatch.setattr(vpn_mgr, "RUN_DIR", run_dir)
    monkeypatch.setattr(vpn_mgr, "LOG_FILE", log_file)
    monkeypatch.setattr(vpn_mgr, "PID_FILE", pid_file)
    monkeypatch.setattr(
        vpn_mgr,
        "get_vpn_status",
        lambda: {"status": "connected", "openvpn_running": False, "tun0_present": True, "vpn_ip": "10.10.15.45"},
    )

    class _FakeProc:
        returncode = 0
        stdout = ""
        stderr = ""

    monkeypatch.setattr(vpn_mgr, "_run_privileged", lambda args, timeout=15: _FakeProc())
    res = vpn_mgr.connect_vpn("lab.ovpn", wait_seconds=2)
    assert res["status"] == "connected"
    assert log_file.is_file() and log_file.read_text(encoding="utf-8") == ""
    assert pid_file.is_file()


def test_agent_cli_vpn_status_dispatches(monkeypatch, capsys):
    from agent import cli as agent_cli

    monkeypatch.setattr(
        agent_cli,
        "get_vpn_status",
        lambda: {"status": "connected", "tun0_present": True, "vpn_ip": "10.10.15.45"},
    )
    rc = agent_cli.main(["vpn-status"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "10.10.15.45" in out


def test_is_pid_running_handles_root_owned_process(monkeypatch):
    def _raise_perm(pid, sig):
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(vpn_mgr.os, "kill", _raise_perm)
    assert vpn_mgr._is_pid_running(9187) is True
