"""Integrity checks, cache cleanup, recent logs, and diagnostics bundle routes."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Query, Request

from app.api.deps import studio_ctx
from app.api.schemas import CacheCleanupRequest
from app.services.maintenance_service import (
    cleanup_cache,
    export_diagnostics_bundle,
    read_recent_logs,
    run_integrity_check,
)

router = APIRouter()


@router.get("/system/integrity")
def system_integrity_route(
    request: Request,
    sync_incomplete: bool = Query(default=False),
) -> dict[str, Any]:
    st = studio_ctx(request)
    return run_integrity_check(
        db=st.db,
        paths=st.paths,
        repo=st.repo,
        sync_incomplete=sync_incomplete,
    )


@router.post("/system/cleanup-cache")
def cleanup_cache_route(request: Request, body: CacheCleanupRequest) -> dict[str, Any]:
    st = studio_ctx(request)
    return cleanup_cache(
        st.paths,
        previews=body.previews,
        waveforms=body.waveforms,
        orphan_tmp=body.orphan_tmp,
    )


@router.get("/system/logs")
def system_logs_route(
    request: Request,
    lines: int = Query(default=120, ge=1, le=1000),
    level: str | None = Query(default=None),
) -> dict[str, Any]:
    st = studio_ctx(request)
    return read_recent_logs(st.paths, lines=lines, level=level)


@router.post("/system/diagnostics-bundle", status_code=201)
def diagnostics_bundle_route(request: Request) -> dict[str, Any]:
    st = studio_ctx(request)
    res = export_diagnostics_bundle(
        db=st.db,
        paths=st.paths,
        repo=st.repo,
        engine=st.engine,
    )
    st.recent_export_paths.add(Path(res["saved_path"]).resolve())
    return res
