"""API under /api/v1. Stage 1 has the app and settings groups only (docs/ARCHITECTURE.md, chapter 6)."""
from __future__ import annotations

import platform
from typing import Any

from fastapi import APIRouter, Depends

from app.api.deps import Container, get_container
from app.core.config import APP_NAME, APP_VERSION
from app.db.migrations import latest_version
from app.services.settings_service import ENGINE_SETTINGS

router = APIRouter(prefix="/api/v1")


@router.get("/health")
def health() -> dict[str, str]:
    # start.ps1 and diagnose.ps1 read app_name and status.
    return {"status": "ok", "app_name": APP_NAME, "version": APP_VERSION}


@router.get("/app/info")
def app_info(c: Container = Depends(get_container)) -> dict[str, Any]:
    return {
        "app_name": APP_NAME,
        "version": APP_VERSION,
        "production_instance": c.production_instance,
        "automation": [
            "jobs", "job_query", "request_id", "generation_preview",
            "activity", "reviewed_edits", "export_receipt", "production_export_selected", "production_pdd4",
            "production_variants_v1", "production_variants_multi", "production_readiness_v1",
            "production_request_summary_v1",
            *(["production_setup_v1"] if c.setup_profile else []),
        ],
        "schema_version": c.db.user_version(),
        "latest_schema_version": latest_version(),
        "python_version": platform.python_version(),
        "data_dir": str(c.paths.data_dir),
    }


@router.get("/settings")
def get_settings(c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.settings.get_all()


@router.patch("/settings")
def patch_settings(body: dict[str, Any], c: Container = Depends(get_container)) -> dict[str, Any]:
    # The service accepts only known keys with valid values.
    saved = c.settings.update(body)
    if ENGINE_SETTINGS.intersection(body):
        c.generation.engine.stop_if_changed(saved)
    return saved
