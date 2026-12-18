"""Instance-specific endpoints for the narrow production MCP client.

A stale client cannot accidentally write to another app, even an older one that
would ignore extra HTTP headers. User confirmation happens in the stdio adapter.
"""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import Container, get_container
from app.core.errors import AppError
from app.core.security import is_safe_name
from app.services.export_service import AudioExportRequest, AudioExportService
from app.services.review import Review
from app.sources.csv_source import SourceReadError


def current(instance: str, c: Container = Depends(get_container)) -> Container:
    if instance != c.production_instance:
        raise AppError("preview_changed", status=409)
    return c


App = Annotated[Container, Depends(current)]
router = APIRouter(prefix="/api/v1/production/{instance}")


class Csv(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    filename: str
    preview_id: str | None = Field(default=None, min_length=1)


@router.post("/csv")
def csv(body: Csv, c: App) -> dict:
    folder = c.paths.data_dir / "production-inbox"
    if not is_safe_name(body.filename) or not body.filename.lower().endswith(".csv"):
        raise AppError("validation_error", status=422)
    path = folder / body.filename
    if not path.is_file() or path.resolve() != path or path.stat().st_nlink != 1:
        raise AppError("source_changed", status=409)
    try:
        if body.preview_id is None:
            return c.sync.import_preview_new("csv", str(path))
        result = c.sync.create_project_from_preview(body.name, body.preview_id, verify_csv=path)
        return {"project_id": result["project"]["id"], "added": result["added"]}
    except SourceReadError as exc:
        raise AppError(exc.code, status=409) from exc


class Reviewed(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: str
    preview_token: str | None = Field(default=None, min_length=1, max_length=100)


class Reading(Reviewed):
    line_id: str
    reading: str = Field(min_length=1)


@router.post("/reading")
def reading(body: Reading, c: App) -> dict:
    return c.lines.update_reviewed(body.project_id, [
        {"line_id": body.line_id, "changes": {"reading": body.reading}}
    ], Review(body.preview_token))


class Generation(Reviewed):
    model_kind: Literal["pdd4"] | None = None
    line_ids: list[str] = Field(min_length=1, max_length=5000)
    count: int = Field(ge=1, le=20)
    mode: Literal["total", "add"]
    request_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")


@router.post("/generation")
def generation(body: Generation, c: App) -> dict:
    return c.generation.enqueue(**body.model_dump(), preview=body.preview_token is None,
                                no_lora=True, location="local", production=True)


class Export(Reviewed):
    line_ids: list[str] | None = Field(default=None, min_length=1, max_length=5000)


@router.post("/export")
def export(body: Export, c: App) -> dict:
    request = AudioExportRequest(
        audio_format="wav", combined_srt=False, combined_wav=False, per_line_srt=False,
        include_verification=True,
        scope="selected" if body.line_ids is not None else "all",
        line_ids=body.line_ids or [],
    )
    return AudioExportService(c.db, c.paths, c.settings, c.lines).export(
        body.project_id, request, review=Review(body.preview_token))
