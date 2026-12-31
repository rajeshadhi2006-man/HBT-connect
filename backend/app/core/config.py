"""Application configuration loaded from environment or secure defaults."""

import os
import sys
from functools import lru_cache
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _resolve_project_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[3]


def _resolve_data_root(project_root: Path) -> Path:
    override = os.environ.get("HTB_CONNECT_DATA_DIR")
    if override:
        return Path(override)
    if getattr(sys, "frozen", False):
        local_app_data = os.environ.get("LOCALAPPDATA")
        base = Path(local_app_data) if local_app_data else Path.home()
        return base / "HTB-Connect"
    return project_root


PROJECT_ROOT = _resolve_project_root()
DATA_ROOT = _resolve_data_root(PROJECT_ROOT)
DEFAULT_DB_PATH = DATA_ROOT / "database" / "htb_connect.db"
KEYS_DIR = DATA_ROOT / "backend" / ".keys"
VPN_PROFILES_DIR = DATA_ROOT / "backend" / ".vpn_profiles"
KALI_AGENT_DIR = (
    PROJECT_ROOT / "kali_agent" / "agent"
    if getattr(sys, "frozen", False)
    else PROJECT_ROOT / "kali-agent" / "agent"
)
WEB_DIST_DIR = (
    PROJECT_ROOT / "desktop_dist"
    if getattr(sys, "frozen", False)
    else PROJECT_ROOT / "desktop" / "dist"
)


class Settings(BaseSettings):
    """Runtime settings for HTB Connect FastAPI backend."""

    model_config = SettingsConfigDict(
        env_prefix="HTB_CONNECT_",
        env_file=str(PROJECT_ROOT / "backend" / ".env"),
        extra="ignore",
    )

    app_name: str = "HTB Connect Backend"
    app_version: str = "1.0.0"
    host: str = "127.0.0.1"
    port: int = Field(default=8765, ge=1024, le=65535)
    database_path: Path = DEFAULT_DB_PATH
    cors_origins: list[str] = [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:8765",
        "http://localhost:8765",
        "app://-",
        "null",
    ]
    command_timeout_seconds: int = Field(default=30, ge=5, le=600)

    @property
    def sqlalchemy_database_url(self) -> str:
        """Build SQLite connection URL and ensure parent directory exists."""
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{self.database_path.as_posix()}"


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
