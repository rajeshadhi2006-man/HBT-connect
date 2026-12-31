"""FastAPI application entrypoint and database bootstrap."""

import asyncio
from contextlib import asynccontextmanager, suppress
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from app.api.ai_unit_routes import router as ai_unit_router
from app.api.ctf_progress_routes import router as ctf_progress_router
from app.api.quickstart_routes import router as quickstart_router
from app.api.routes import router as api_router
from app.api.routes import ws_router
from app.api.targets_recon_routes import router as targets_recon_router
from app.api.targets_recon_routes import terminal_ws_router
from app.api.vm_kali_routes import router as vm_kali_router
from app.api.vpn_network_routes import router as vpn_network_router
from app.core.config import WEB_DIST_DIR, get_settings
from app.core.security import get_or_create_api_token, verify_api_token
from app.database.session import SessionLocal, engine
from app.models import ApplicationSetting, AuditLog, Base, User
from app.services.audit_service import record_audit_log
from app.services.watchdog_service import watchdog_loop


def initialize_database() -> None:
    """Create schema tables and seed initial non-secret defaults idempotently."""
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        default_user = db.scalar(select(User).where(User.username == "operator"))
        if default_user is None:
            db.add(
                User(
                    username="operator",
                    display_name="Local Operator",
                    role="operator",
                    is_active=True,
                )
            )
            db.commit()

        defaults = [
            ("backend.bind_host", "127.0.0.1", "string", "Localhost API bind address"),
            ("backend.port", "8765", "integer", "FastAPI service port"),
            ("ssh.default_port", "22", "integer", "Default SSH port for Kali VM"),
            ("vpn.auto_reconnect", "false", "boolean", "Safely retry VPN on disconnect"),
            ("recon.command_timeout_sec", "60", "integer", "Execution timeout for Kali commands"),
        ]
        for key, value, value_type, description in defaults:
            existing = db.scalar(
                select(ApplicationSetting).where(ApplicationSetting.key == key)
            )
            if existing is None:
                db.add(
                    ApplicationSetting(
                        key=key,
                        value=value,
                        value_type=value_type,
                        description=description,
                    )
                )
        db.commit()

        has_logs = db.scalar(select(AuditLog.id).limit(1))
        if has_logs is None:
            record_audit_log(
                db,
                actor="system",
                action="system_initialized",
                resource_type="backend",
                resource_id="phase1",
                details="HTB Connect backend and SQLite database initialized.",
            )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite schema, local API token, defaults, and 24/7 watchdog."""
    get_or_create_api_token()
    initialize_database()
    watchdog_task = asyncio.create_task(watchdog_loop())
    try:
        yield
    finally:
        watchdog_task.cancel()
        with suppress(asyncio.CancelledError):
            await watchdog_task


def create_app() -> FastAPI:
    """Construct configured FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def require_local_api_token(request: Request, call_next):
        if request.method == "OPTIONS" or request.url.path == "/api/v1/health":
            return await call_next(request)
        if request.url.path.startswith("/api/"):
            token = request.headers.get("X-HTB-Token")
            if not verify_api_token(token):
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Missing or invalid X-HTB-Token."},
                )
        return await call_next(request)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-HTB-Token"],
    )
    app.include_router(api_router)
    app.include_router(vm_kali_router)
    app.include_router(vpn_network_router)
    app.include_router(targets_recon_router)
    app.include_router(ctf_progress_router)
    app.include_router(quickstart_router)
    app.include_router(ai_unit_router)
    app.include_router(ws_router)
    app.include_router(terminal_ws_router)

    if WEB_DIST_DIR.is_dir():
        assets_dir = WEB_DIST_DIR / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/", include_in_schema=False)
        async def serve_web_index():
            return FileResponse(str(WEB_DIST_DIR / "index.html"))

    return app


app = create_app()
