"""Phase 4 tests: HTB targets, challenge sessions, authorized recon guards, and Kali recon builder."""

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

from agent.recon.runner import build_recon_command
from app.main import app
from conftest import authenticated_client


def test_target_crud_sessions_and_dancing_seed():
    with authenticated_client(app) as client:
        seed_res = client.post("/api/v1/targets/seed-dancing")
        assert seed_res.status_code == 200
        dancing = seed_res.json()
        assert dancing["name"] == "Dancing"
        assert dancing["target_ip"] is None

        # User sets spawned IP dynamically
        upd = client.put(
            f"/api/v1/targets/{dancing['id']}",
            json={"target_ip": "10.129.10.25", "discovered_services": "445/tcp smb"},
        )
        assert upd.status_code == 200
        assert upd.json()["target_ip"] == "10.129.10.25"

        # Start and stop session
        s_start = client.post(f"/api/v1/targets/{dancing['id']}/sessions/start")
        assert s_start.status_code == 200
        session_id = s_start.json()["id"]

        s_stop = client.post(
            f"/api/v1/targets/sessions/{session_id}/stop",
            json={"summary": "Enumerated SMB shares"},
        )
        assert s_stop.status_code == 200
        assert s_stop.json()["status"] == "stopped"

        # Clean up test target
        del_res = client.delete(f"/api/v1/targets/{dancing['id']}?confirm=true")
        assert del_res.status_code == 200


def test_recon_blocks_public_ips_and_unconfirmed_execution():
    with authenticated_client(app) as client:
        pub_target = client.post(
            "/api/v1/targets",
            json={
                "name": "InvalidPublicTest",
                "category": "Machines",
                "difficulty": "Easy",
                "target_ip": "8.8.8.8",
            },
        ).json()

        prev_bad = client.post(
            "/api/v1/recon/preview",
            json={"target_id": pub_target["id"], "profile": "nmap_service"},
        )
        assert prev_bad.status_code == 400
        assert "non-lab IP" in prev_bad.json()["detail"]

        # Valid HTB private target previews cleanly
        lab_target = client.post(
            "/api/v1/targets",
            json={
                "name": "AuthorizedLabTest",
                "category": "Starting Point",
                "difficulty": "Tier 0",
                "target_ip": "10.129.5.12",
            },
        ).json()

        prev_ok = client.post(
            "/api/v1/recon/preview",
            json={"target_id": lab_target["id"], "profile": "smb_enum"},
        )
        assert prev_ok.status_code == 200
        assert prev_ok.json()["command_preview"] == "smbclient -L //10.129.5.12 -N"

        # Unconfirmed execute must be rejected
        exec_no_confirm = client.post(
            "/api/v1/recon/execute",
            json={"target_id": lab_target["id"], "profile": "smb_enum", "confirm": False},
        )
        assert exec_no_confirm.status_code == 400

        client.delete(f"/api/v1/targets/{pub_target['id']}?confirm=true")
        client.delete(f"/api/v1/targets/{lab_target['id']}?confirm=true")


def test_kali_agent_recon_command_builder_rejects_injection():
    tool, argv = build_recon_command("nmap_service", "10.129.1.44")
    assert tool == "nmap"
    assert argv == ["nmap", "-sC", "-sV", "10.129.1.44"]

    with pytest.raises(ValueError):
        build_recon_command("nmap_custom_ports", "10.129.1.44", ports="80;id")
    with pytest.raises(ValueError):
        build_recon_command("nmap_service", "10.129.1.44 && whoami")
