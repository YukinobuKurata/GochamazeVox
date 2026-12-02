"""FastAPI application factory, lifecycle management, and static frontend serving."""
from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from logging.handlers import RotatingFileHandler
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routers import ALL_API_ROUTERS
from app.core.config import APP_DISPLAY_NAME, APP_VERSION, AppPaths
from app.core.i18n import RequestLanguageMiddleware
from app.core.security import LocalSecurityMiddleware, redact_secrets
from app.db.database import Database
from app.db.migrations import run_migrations
from app.engines.base import TTSEngineAdapter
from app.engines.local_worker import LocalIrodoriWorkerAdapter
from app.services.backup_service import run_daily_auto_backup_if_needed
from app.services.google_sheets_service import GoogleSheetsService
from app.services.queue_service import EventBroadcaster, GenerationQueueService
from app.services.repository import StudioRepository


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        return True


def _configure_logging(logs_dir: Path) -> None:
    logs_dir.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger("app")
    if root.handlers:
        return
    root.setLevel(logging.INFO)
    handler = RotatingFileHandler(
        logs_dir / "backend.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    handler.addFilter(RedactingFilter())
    root.addHandler(handler)


@dataclass
class StudioState:
    paths: AppPaths
    db: Database
    repo: StudioRepository
    engine: TTSEngineAdapter
    broadcaster: EventBroadcaster
    queue: GenerationQueueService
    google_sheets: GoogleSheetsService
    recent_export_paths: set[Path] = field(default_factory=set)


def create_app(
    *,
    paths: AppPaths | None = None,
    engine_override: TTSEngineAdapter | None = None,
    start_worker: bool = True,
) -> FastAPI:
    app_paths = paths or AppPaths()
    app_paths.ensure_directories()
    _configure_logging(app_paths.logs_dir)

    db = Database(app_paths.db_path)
    run_migrations(db, backups_dir=app_paths.backups_dir)
    repo = StudioRepository(db, app_paths)
    repo.ensure_system_unassigned_character()
    settings = repo.get_app_settings()

    if engine_override is not None:
        engine: TTSEngineAdapter = engine_override
    else:
        engine = LocalIrodoriWorkerAdapter(
            irodori_python_path=settings.get("irodori_python_path", ""),
            irodori_tts_dir=settings.get("irodori_tts_dir", ""),
            worker_script_path=app_paths.worker_script_path,
        )

    broadcaster = EventBroadcaster()
    queue_service = GenerationQueueService(
        db=db,
        paths=app_paths,
        repo=repo,
        engine=engine,
        broadcaster=broadcaster,
    )
    google_sheets = GoogleSheetsService(app_paths)
    studio_state = StudioState(
        paths=app_paths,
        db=db,
        repo=repo,
        engine=engine,
        broadcaster=broadcaster,
        queue=queue_service,
        google_sheets=google_sheets,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if start_worker:
            queue_service.start()

            def _bg_auto_backup() -> None:
                try:
                    run_daily_auto_backup_if_needed(db=db, paths=app_paths, repo=repo)
                except Exception as exc:
                    logging.getLogger("app.backup").warning("Daily auto backup skipped/failed: %s", exc)

            threading.Thread(
                target=_bg_auto_backup,
                name="irodori-auto-backup",
                daemon=True,
            ).start()
        try:
            yield
        finally:
            if start_worker:
                queue_service.stop()

    app = FastAPI(title=APP_DISPLAY_NAME, version=APP_VERSION, lifespan=lifespan)
    app.state.studio = studio_state

    app.add_middleware(LocalSecurityMiddleware)
    app.add_middleware(RequestLanguageMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:8765",
            "http://localhost:8765",
        ],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for api_router in ALL_API_ROUTERS:
        app.include_router(api_router, prefix="/api/v1")

    # Serve built React SPA if frontend/dist exists
    dist_dir = app_paths.frontend_dist_dir
    if dist_dir.is_dir():
        assets_dir = dist_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            candidate = (dist_dir / full_path).resolve()
            if full_path and dist_dir.resolve() in candidate.parents and candidate.is_file():
                if candidate.name == "index.html":
                    return FileResponse(
                        str(candidate),
                        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
                    )
                return FileResponse(str(candidate))
            return FileResponse(
                str(dist_dir / "index.html"),
                headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
            )

    return app

