"""Phase 6 tests: API token authentication, WebSocket auth guards, and packaging entrypoint."""

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.security import get_or_create_api_token
from app.main import app
import run_backend


def test_api_token_required_for_protected_endpoints():
    with TestClient(app) as client:
        # Health remains accessible
        health = client.get("/api/v1/health")
        assert health.status_code == 200

        # Missing token rejected
        unauth = client.get("/api/v1/dashboard/status")
        assert unauth.status_code == 401

        # Invalid token rejected
        bad = client.get("/api/v1/settings", headers={"X-HTB-Token": "wrong-token"})
        assert bad.status_code == 401

        # Valid token succeeds
        token = get_or_create_api_token()
        ok = client.get("/api/v1/settings", headers={"X-HTB-Token": token})
        assert ok.status_code == 200


def test_websockets_reject_unauthenticated_clients():
    with TestClient(app) as client:
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/ws/status?token=invalid"):
                pass

        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/ws/terminal/test-1?token=invalid"):
                pass


def test_run_backend_entrypoint_imports():
    assert callable(run_backend.main)
