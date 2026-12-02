"""Compatibility facade for v1 API router and monkeypatch targets.

Domain endpoints live under ``app.api.routers.*`` and are registered in ``app.main``.
``open_native_picker``, ``reveal_in_explorer``, and ``schedule_server_restart`` remain
bound on this module so existing callers and test monkeypatches continue to work.
"""
from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import AUDIO_EXTS, IMAGE_EXTS, MODEL_EXTS
from app.api.routers import ALL_API_ROUTERS
from app.services.native_dialog import open_native_picker, reveal_in_explorer
from app.services.restart_service import schedule_server_restart


def build_api_router() -> APIRouter:
    router = APIRouter(prefix="/api/v1")
    for sub_router in ALL_API_ROUTERS:
        router.include_router(sub_router)
    return router


__all__ = [
    "AUDIO_EXTS",
    "IMAGE_EXTS",
    "MODEL_EXTS",
    "build_api_router",
    "open_native_picker",
    "reveal_in_explorer",
    "schedule_server_restart",
]
