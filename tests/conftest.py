"""Shared pytest helpers for authenticated local API calls."""

import sys
from contextlib import contextmanager
from pathlib import Path
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
KALI_AGENT_DIR = ROOT_DIR / "kali-agent"
for p in (BACKEND_DIR, KALI_AGENT_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app.core.security import get_or_create_api_token


@contextmanager
def authenticated_client(app):
    """Yield a FastAPI TestClient pre-configured with the local X-HTB-Token."""
    with TestClient(app) as client:
        client.headers["X-HTB-Token"] = get_or_create_api_token()
        yield client
