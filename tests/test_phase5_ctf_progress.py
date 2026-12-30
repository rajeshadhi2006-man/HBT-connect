"""Phase 5 tests: CTF notes, masked/encrypted flag storage, writeup templates, and daily progress."""

import sys
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app
from conftest import authenticated_client


def test_ctf_notes_search_flags_and_writeups():
    secret_flag = "HTB{s3cr3t_t0p_fl4g_9988}"
    with authenticated_client(app) as client:
        target = client.post(
            "/api/v1/targets",
            json={
                "name": "Phase5Box",
                "category": "Machines",
                "difficulty": "Easy",
                "operating_system": "Linux",
                "target_ip": "10.129.2.20",
                "tags": "linux,http,ssh",
            },
        ).json()

        # Search by tag
        search_res = client.get("/api/v1/ctf/search?tag=http")
        assert search_res.status_code == 200
        assert any(t["id"] == target["id"] for t in search_res.json())

        # Create CTF note
        note_res = client.post(
            "/api/v1/ctf/notes",
            json={
                "target_id": target["id"],
                "section": "Enumeration",
                "title": "Port 80 Findings",
                "content_markdown": "Found `/admin` endpoint.",
            },
        )
        assert note_res.status_code == 200

        # Store flag -> list endpoint must mask flag and never return plaintext
        flag_res = client.post(
            "/api/v1/flags",
            json={
                "target_id": target["id"],
                "flag_type": "user",
                "flag_value": secret_flag,
                "is_verified": True,
            },
        )
        assert flag_res.status_code == 200
        flag_id = flag_res.json()["id"]

        list_flags = client.get(f"/api/v1/flags?target_id={target['id']}")
        assert list_flags.status_code == 200
        assert secret_flag not in list_flags.text
        assert "HTB************88}" in list_flags.text

        # Unconfirmed reveal must fail
        bad_reveal = client.post(f"/api/v1/flags/{flag_id}/reveal", json={"confirm": False})
        assert bad_reveal.status_code == 400

        # Confirmed reveal decrypts flag
        ok_reveal = client.post(f"/api/v1/flags/{flag_id}/reveal", json={"confirm": True})
        assert ok_reveal.status_code == 200
        assert ok_reveal.json()["value"] == secret_flag

        # Template generation includes note and masks flags
        tpl_res = client.get(f"/api/v1/writeups/template/{target['id']}")
        assert tpl_res.status_code == 200
        tpl_md = tpl_res.json()["content_markdown"]
        assert "Port 80 Findings" in tpl_md
        assert secret_flag not in tpl_md

        # Save & export writeup
        w_res = client.post(
            "/api/v1/writeups",
            json={
                "target_id": target["id"],
                "title": "Phase5Box Write-up",
                "content_markdown": tpl_md,
            },
        )
        assert w_res.status_code == 200
        w_id = w_res.json()["id"]
        exp_res = client.post(f"/api/v1/writeups/{w_id}/export")
        assert exp_res.status_code == 200
        assert exp_res.json()["is_exported"] is True

        client.delete(f"/api/v1/targets/{target['id']}?confirm=true")


def test_daily_progress_and_streak():
    today = date.today()
    yesterday = today - timedelta(days=1)
    with authenticated_client(app) as client:
        for d in (yesterday, today):
            res = client.put(
                "/api/v1/progress/daily",
                json={
                    "log_date": d.isoformat(),
                    "challenges_completed": 1,
                    "learning_hours": 1.5,
                    "easy_count": 1,
                    "medium_count": 0,
                    "hard_count": 0,
                    "notes": "Practiced enumeration",
                },
            )
            assert res.status_code == 200

        summary = client.get("/api/v1/progress/summary?days=14")
        assert summary.status_code == 200
        data = summary.json()
        assert data["streak_days"] >= 2
        assert data["today_challenges"] >= 1
        assert len(data["history"]) == 14
