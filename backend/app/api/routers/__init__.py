"""Domain APIRouter registry for GochamazeVox v1 REST + SSE API."""
from __future__ import annotations

from fastapi import APIRouter

from app.api.routers import (
    backups,
    dialogues,
    dictionaries,
    export,
    google_sheets,
    jobs,
    library,
    maintenance,
    presets,
    projects,
    quick,
    scripts,
    system,
    takes,
)

ALL_API_ROUTERS: tuple[APIRouter, ...] = (
    system.router,
    maintenance.router,
    backups.router,
    projects.router,
    export.router,
    scripts.router,
    google_sheets.router,
    presets.router,
    dialogues.router,
    takes.router,
    dictionaries.router,
    jobs.router,
    library.router,
    quick.router,
)

__all__ = ["ALL_API_ROUTERS"]
