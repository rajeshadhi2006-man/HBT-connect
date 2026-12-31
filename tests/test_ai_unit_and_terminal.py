"""Tests for AI Kali Unit activation, authorized HTB link enforcement, encrypted key handling, and external SSH launch."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app
from app.services import ai_unit_service, terminal_service
from conftest import authenticated_client


def test_validate_authorized_htb_link_allows_htb_and_blocks_external():
    parsed = ai_unit_service.validate_authorized_htb_link(
        "https://app.hackthebox.com/machines/Dancing"
    )
    assert parsed["authorized_link"] == "https://app.hackthebox.com/machines/Dancing"
    assert parsed["inferred_name"] == "Dancing"

    ip_only = ai_unit_service.validate_authorized_htb_link("10.129.98.150")
    assert ip_only["inferred_ip"] == "10.129.98.150"

    with pytest.raises(ValueError, match="non-HTB link host"):
        ai_unit_service.validate_authorized_htb_link("https://example.com/machines/foo")

    with pytest.raises(ValueError, match="Authorized link must"):
        ai_unit_service.validate_authorized_htb_link("8.8.8.8")


def test_ai_unit_config_encrypts_api_key_and_requires_confirmation():
    with authenticated_client(app) as client:
        # Refuses activation without explicit confirmation
        res_unconf = client.put(
            "/api/v1/ai-unit/config",
            json={
                "activated": True,
                "authorization_confirmed": False,
                "authorized_link": "https://app.hackthebox.com/machines/Dancing",
                "target_ip": "10.129.10.25",
            },
        )
        assert res_unconf.status_code == 400

        # Configure with encrypted API key and explicit confirmation
        secret_key = "sk-test-super-secret-value-123"
        res_ok = client.put(
            "/api/v1/ai-unit/config",
            json={
                "activated": True,
                "authorization_confirmed": True,
                "provider": "openai",
                "model": "gpt-4o-mini",
                "api_key": secret_key,
                "authorized_link": "https://app.hackthebox.com/machines/Dancing",
                "target_ip": "10.129.10.25",
            },
        )
        assert res_ok.status_code == 200
        body = res_ok.json()
        assert body["activated"] is True
        assert body["api_key_configured"] is True
        assert secret_key not in res_ok.text

        # State GET also never returns the plaintext key
        res_state = client.get("/api/v1/ai-unit/state")
        assert res_state.status_code == 200
        assert secret_key not in res_state.text
        assert res_state.json()["api_key_configured"] is True

        # Reset provider to built_in and remove key cleanly
        client.put(
            "/api/v1/ai-unit/config",
            json={"activated": False, "provider": "built_in", "api_key": ""},
        )


def test_ai_unit_run_and_analyze_on_authorized_htb_target(monkeypatch):
    def _fake_auto_enum(_db, *, target_id: int, confirm: bool = False):
        assert confirm is True
        return {
            "target_id": target_id,
            "target_name": "Dancing",
            "target_ip": "10.129.10.25",
            "open_ports": [
                {"port": 445, "proto": "tcp", "service": "microsoft-ds", "banner": "Windows SMB"},
                {"port": 80, "proto": "tcp", "service": "http", "banner": "nginx"},
            ],
            "discovered_services": "445/tcp (microsoft-ds), 80/tcp (http)",
            "steps": [{"step": "nmap_service_pn", "status": "completed", "detail": "2 ports open"}],
            "nmap_output": "445/tcp open microsoft-ds\n80/tcp open http",
        }

    monkeypatch.setattr(ai_unit_service, "auto_enumerate_htb_target", _fake_auto_enum)

    with authenticated_client(app) as client:
        client.put(
            "/api/v1/ai-unit/config",
            json={
                "activated": False,
                "provider": "built_in",
                "authorization_confirmed": True,
                "authorized_link": "https://app.hackthebox.com/machines/Dancing",
                "target_ip": "10.129.10.25",
            },
        )

        # Must refuse if not activated and activate_now=False
        res_inactive = client.post("/api/v1/ai-unit/run", json={"target_ip": "10.129.10.25"})
        assert res_inactive.status_code == 400

        # Run with activate_now=True + explicit confirmation on isolated test machine
        res_run = client.post(
            "/api/v1/ai-unit/run",
            json={
                "authorized_link": "https://app.hackthebox.com/machines/TestAiUnitLab",
                "target_ip": "10.129.10.26",
                "activate_now": True,
                "authorization_confirmed": True,
            },
        )
        assert res_run.status_code == 200
        report = res_run.json()
        assert report["status"] == "completed"
        assert report["target_ip"] == "10.129.10.26"
        assert any("smbclient -L //10.129.10.26 -N" in c["command"] for c in report["recommended_commands"])

        res_analyze = client.post(
            "/api/v1/ai-unit/analyze",
            json={
                "question": "What should I check on SMB port 445?",
                "terminal_output": "445/tcp open microsoft-ds",
            },
        )
        assert res_analyze.status_code == 200
        ans = res_analyze.json()
        assert "smbclient" in ans["answer"].lower()
        assert len(ans["recommended_commands"]) >= 2

        client.delete(f"/api/v1/targets/{report['target_id']}?confirm=true")
        client.put(
            "/api/v1/ai-unit/config",
            json={"activated": False, "authorization_confirmed": False, "authorized_link": "", "target_ip": "", "target_name": ""},
        )


def test_open_external_ssh_terminal_spawns_safely(tmp_path, monkeypatch):
    fake_key = tmp_path / "htb_connect_ed25519"
    fake_key.write_text("dummy", encoding="utf-8")
    monkeypatch.setattr(terminal_service, "DEFAULT_KEY_PATH", fake_key)
    monkeypatch.setattr(
        terminal_service,
        "get_selected_kali_vm",
        lambda _db: SimpleNamespace(guest_ip="10.181.107.99", ssh_username="kali", ssh_port=22),
    )

    spawned = {}

    def _fake_popen(cmd, **kwargs):
        spawned["cmd"] = cmd
        spawned["kwargs"] = kwargs
        return SimpleNamespace(pid=12345)

    monkeypatch.setattr(terminal_service.shutil, "which", lambda name: f"C:\\Windows\\System32\\{name}.exe" if name in {"ssh", "wt"} else None)
    monkeypatch.setattr(terminal_service.subprocess, "Popen", _fake_popen)

    with authenticated_client(app) as client:
        res = client.post("/api/v1/terminal/open-external")
        assert res.status_code == 200
        data = res.json()
        assert data["launched"] is True
        assert data["host"] == "10.181.107.99"
        assert spawned["kwargs"]["shell"] is False
        assert "kali@10.181.107.99" in spawned["cmd"]
