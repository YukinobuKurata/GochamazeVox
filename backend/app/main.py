from __future__ import annotations

import logging
import os
import threading
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import (
    automation_routes,
    backup_routes,
    character_routes,
    diagnostics_routes,
    dictionary_routes,
    export_routes,
    generation_routes,
    history_routes,
    production_routes,
    sync_routes,
    trial_routes,
    work_routes,
)
from app.api.deps import Container
from app.api.routes import router
from app.core.config import (
    APP_NAME,
    APP_VERSION,
    DEV_ENV,
    AppPaths,
    adopt_legacy_db,
    check_app_folder,
    check_not_v08_data,
    default_data_dir,
    repo_root,
)
from app.core.errors import error_body, install_error_handlers
from app.core.logging_setup import setup_logging
from app.core.security import HostOriginMiddleware, is_within
from app.db.activity import OriginMiddleware
from app.db.database import Database
from app.db.migrations import migrate
from app.engine.client import WorkerCommand
from app.engine.engine import v5_worker_command
from app.services.backup_service import BackupService, DailyBackups, apply_pending_restore
from app.services.events import EventBus
from app.services.generation_service import GenerationService
from app.services.line_service import LineService
from app.services.settings_service import SettingsService
from app.services.sync_service import SyncService
from app.services.task_exchange import TaskExchange
from colab_runner.runner import ColabRunner

log = logging.getLogger(__name__)

DEV_ORIGINS = ("http://127.0.0.1:5173", "http://localhost:5173")


def create_app(
    data_dir: Path | None = None,
    *,
    setup_profile=None,
    dist_dir: Path | None = None,
    worker_command: Callable[[dict[str, Any]], WorkerCommand] | None = None,
    google_api: Callable[[], Any] | None = None,
    colab_cli: Callable[[dict[str, Any]], Any] | None = None,
) -> FastAPI:
    """``worker_command``, ``google_api`` and ``colab_cli`` replace the v5 worker, the Google API and
    the Colab CLI. Automated tests only."""
    paths = AppPaths(Path(data_dir).resolve() if data_dir else default_data_dir())
    dist = dist_dir if dist_dir is not None else paths.frontend_dist_dir

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Before anything is written: 0.8 app and data folders must stay untouched.
        check_app_folder(repo_root())
        check_not_v08_data(paths.data_dir)
        setup_logging(paths.logs_dir)
        log.info("Starting %s %s (data folder: %s)", APP_NAME, APP_VERSION, paths.data_dir.name)
        adopt_legacy_db(paths.data_dir)
        apply_pending_restore(paths)
        paths.ensure_directories()
        db = Database(paths.db_path)
        migrate(db, paths.pre_migrate_dir)
        settings = SettingsService(db)
        app.state.backup = BackupService(paths, db)
        bus = EventBus()
        generation = GenerationService(db, paths, settings, bus, worker_command or v5_worker_command)
        sync = SyncService(db, paths, settings, google_api)
        exchange = TaskExchange(db, paths, settings, bus)
        colab = ColabRunner(paths, exchange, cli_factory=colab_cli)
        generation.runners["colab"] = colab
        colab.notify = lambda: generation.publish_status()
        app.state.container = Container(
            paths=paths, db=db, settings=settings, bus=bus, generation=generation, sync=sync,
            setup_profile=setup_profile,
            lines=LineService(db, paths, settings), exchange=exchange, colab=colab,
        )
        if settings.get_all().get("colab_consented"):
            # Sessions of this app left from an earlier run (the PC or the app stopped).
            threading.Thread(target=colab.sweep, args=(settings.get_all(),), daemon=True, name="colab-sweep").start()
        with DailyBackups(db, paths, lambda: settings.get_all()["daily_backup_keep"]):
            generation.start()
            try:
                yield
            finally:
                generation.stop()
        log.info("Stopped %s", APP_NAME)

    app = FastAPI(title=f"{APP_NAME} API", version=APP_VERSION, lifespan=lifespan)
    extra = DEV_ORIGINS if os.environ.get(DEV_ENV) == "1" else ()
    app.add_middleware(OriginMiddleware)
    app.add_middleware(HostOriginMiddleware, extra_origins=extra)
    install_error_handlers(app)
    app.include_router(router)
    app.include_router(automation_routes.router)
    app.include_router(production_routes.router)
    app.include_router(generation_routes.router)
    app.include_router(sync_routes.router)
    app.include_router(export_routes.router)
    app.include_router(work_routes.router)
    app.include_router(history_routes.router)
    app.include_router(dictionary_routes.router)
    app.include_router(character_routes.router)
    app.include_router(character_routes.group_router)
    app.include_router(trial_routes.router)
    app.include_router(backup_routes.router)
    app.include_router(diagnostics_routes.router)
    _mount_frontend(app, dist)
    return app


def _mount_frontend(app: FastAPI, dist: Path) -> None:
    index = dist / "index.html"
    if not index.is_file():
        return
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse(error_body("not_found"), status_code=404)
        candidate = (dist / path).resolve()
        if path and candidate.is_file() and is_within(candidate, dist):
            return FileResponse(candidate)
        return FileResponse(index)
