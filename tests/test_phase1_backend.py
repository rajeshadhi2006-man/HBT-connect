"""Phase 1 backend verification tests."""

import sys
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import inspect

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.security import redact_sensitive_text
from app.database.session import engine
from app.main import app, initialize_database
from conftest import authenticated_client


def test_database_tables_created():
    initialize_database()
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    expected = {
        "users",
        "devices",
        "virtual_machines",
        "vpn_sessions",
        "network_interfaces",
        "htb_targets",
        "challenge_sessions",
        "scan_history",
        "command_history",
        "ctf_notes",
        "flags",
        "writeups",
        "daily_progress",
        "audit_logs",
        "application_settings",
    }
    assert expected.issubset(tables)


def test_health_and_dashboard_endpoints():
    with authenticated_client(app) as client:
        health_res = client.get("/api/v1/health")
        assert health_res.status_code == 200
        health_data = health_res.json()
        assert health_data["status"] == "ok"
        assert health_data["database_connected"] is True
        assert health_data["database_tables"] >= 15

        dash_res = client.get("/api/v1/dashboard/status")
        assert dash_res.status_code == 200
        dash_data = dash_res.json()
        assert dash_data["backend_online"] is True
        assert dash_data["database_connected"] is True
        assert "virtualbox" in dash_data
        assert "host_metrics" in dash_data
        assert dash_data["host_metrics"]["ram_total_gb"] > 0


def test_settings_upsert_and_audit_log():
    with authenticated_client(app) as client:
        put_res = client.put(
            "/api/v1/settings",
            json={
                "key": "ui.refresh_interval_sec",
                "value": "5",
                "value_type": "integer",
                "description": "Dashboard polling interval",
            },
        )
        assert put_res.status_code == 200
        assert put_res.json()["value"] == "5"

        list_res = client.get("/api/v1/settings")
        assert list_res.status_code == 200
        keys = {item["key"] for item in list_res.json()}
        assert "ui.refresh_interval_sec" in keys

        logs_res = client.get("/api/v1/audit-logs?limit=10")
        assert logs_res.status_code == 200
        actions = [entry["action"] for entry in logs_res.json()]
        assert "setting_updated" in actions


def test_redact_sensitive_text():
    sample = "auth password=supersecret and -----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----"
    redacted = redact_sensitive_text(sample)
    assert "supersecret" not in redacted
    assert "BEGIN PRIVATE KEY" not in redacted
