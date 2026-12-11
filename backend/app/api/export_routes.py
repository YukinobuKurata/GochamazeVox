"""Audio export endpoints for the work screen."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.api.deps import Container, get_container
from app.services.export_service import AudioExportRequest, AudioExportService

router = APIRouter(prefix="/api/v1/projects/{project_id}/exports/audio")


def export_service(c: Container = Depends(get_container)) -> AudioExportService:
    return AudioExportService(c.db, c.paths, c.settings, c.lines)


@router.post("/preview")
def preview_audio(
    project_id: str, body: AudioExportRequest, service: AudioExportService = Depends(export_service),
) -> dict[str, Any]:
    return service.preview(project_id, body)


@router.post("")
def export_audio(
    project_id: str, body: AudioExportRequest, service: AudioExportService = Depends(export_service),
) -> dict[str, Any]:
    return service.export(project_id, body)
