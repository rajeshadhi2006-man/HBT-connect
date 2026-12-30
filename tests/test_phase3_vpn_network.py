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
