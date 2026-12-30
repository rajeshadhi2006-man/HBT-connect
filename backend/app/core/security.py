"""Local encryption and secret-redaction helpers."""

import base64
import hashlib
import hmac
import os
import re
import secrets
from pathlib import Path
from cryptography.fernet import Fernet

from app.core.config import KEYS_DIR

API_TOKEN_PATH = KEYS_DIR / "local_api.token"


_SENSITIVE_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(r"(?i)(password|passwd|secret|token|api[_-]?key)\s*[:=]\s*\S+"),
]


def derive_local_fernet_key(secret_material: str) -> bytes:
    """Derive a deterministic 32-byte Fernet key from local secret material."""
    digest = hashlib.sha256(secret_material.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def generate_ephemeral_key() -> bytes:
    """Generate a random Fernet key when initializing local secret storage."""
    return Fernet.generate_key()


def redact_sensitive_text(text: str) -> str:
    """Scrub private keys and credential patterns before logging or returning text."""
    redacted = text
    for pattern in _SENSITIVE_PATTERNS:
        redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


def get_machine_binding_seed() -> str:
    """Return non-secret local host identifier used only for local key derivation hints."""
    return f"{os.name}:{os.environ.get('COMPUTERNAME', 'local')}"


def get_or_create_api_token() -> str:
    """Return the active local API token from env or backend/.keys/local_api.token."""
    env_token = os.environ.get("HTB_CONNECT_API_TOKEN", "").strip()
    if env_token:
        return env_token

    API_TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    if API_TOKEN_PATH.is_file():
        existing = API_TOKEN_PATH.read_text(encoding="utf-8").strip()
        if existing:
            return existing

    token = secrets.token_urlsafe(32)
    API_TOKEN_PATH.write_text(token, encoding="utf-8")
    if os.name != "nt":
        os.chmod(API_TOKEN_PATH, 0o600)
    return token


def verify_api_token(candidate: str | None) -> bool:
    """Constant-time verification of the local desktop-to-backend token."""
    if not candidate:
        return False
    expected = get_or_create_api_token()
    return hmac.compare_digest(candidate.strip(), expected)
