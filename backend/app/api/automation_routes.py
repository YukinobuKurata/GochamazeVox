"""Reviewable operations. Omitted token means preview, never apply."""
from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import Container, get_container
from app.api.sync_routes import ProjectCreate, SourceConnect
from app.core.errors import AppError
from app.db.database import loads_json
from app.services import repo
from app.services.dictionary_service import DictionaryService, EntryInput
from app.services.review import Review
from app.sources.csv_source import SourceReadError

router = APIRouter(prefix="/api/v1")
App = Annotated[Container, Depends(get_container)]


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preview_token: str | None = Field(default=None, min_length=1, max_length=100)


class Project(Change, ProjectCreate):
    pass


@router.post("/automation/projects")
def project(body: Project, c: App) -> dict:
    name = body.name.strip()
    if not name:
        raise AppError("validation_error", status=422)
    with c.db.transaction() as conn:
        if conn.execute("SELECT 1 FROM projects WHERE name=? AND deleted_at IS NULL", (name,)).fetchone():
            raise AppError("project_exists", status=409)
        preview = Review(body.preview_token).preview({"name": name}, "project")
        if preview:
            return preview
        return {"project_id": repo.create_project(conn, name)["id"]}


class Source(Change, SourceConnect):
    pass


@router.post("/automation/projects/{project_id}/source")
def connect(project_id: str, body: Source, c: App) -> dict:
    try:
        result = c.sync.connect(project_id, **body.model_dump(exclude={"preview_token"}), review=Review(body.preview_token))
    except SourceReadError as exc:
        raise AppError(exc.code, status=400) from exc
    return result if "preview_token" in result else {"project_id": project_id, "kind": result["kind"]}


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line_id: str
    changes: dict[str, Any]


class Edits(Change):
    edits: list[Edit] = Field(min_length=1, max_length=500)


@router.post("/automation/projects/{project_id}/edit")
def update_lines(project_id: str, body: Edits, c: App) -> dict:
    return c.lines.update_reviewed(project_id, [e.model_dump() for e in body.edits], Review(body.preview_token))


class Add(Change):
    text: str = Field(min_length=1, max_length=500_000)


@router.post("/automation/projects/{project_id}/add")
def add(project_id: str, body: Add, c: App) -> dict:
    return c.lines.paste(project_id, body.text, review=Review(body.preview_token))


class Reject(Change):
    rejected: bool


@router.post("/automation/takes/{take_id}/reject")
def reject(take_id: str, body: Reject, c: App) -> dict:
    return c.lines.patch_take(take_id, {"rejected": body.rejected}, review=Review(body.preview_token)) or {"ok": True}


class Entry(Change, EntryInput):
    pass


@router.post("/automation/dictionaries/{dictionary_id}/entry")
def entry(dictionary_id: str, body: Entry, c: App) -> dict:
    value = EntryInput(**body.model_dump(exclude={"preview_token"}))
    return DictionaryService(c.db).edit(dictionary_id, None, value, review=Review(body.preview_token))


@router.get("/projects/{project_id}/activity")
def activity(project_id: str, c: App, origin: Literal["GUI","CLI","MCP","unknown"] | None = None,
             failed: bool = False, since: str | None = None, before: int | None = None,
             request_id: str | None = None, limit: int = Query(default=100, ge=1, le=500)) -> list[dict]:
    with c.db.readonly() as conn:
        rows = conn.execute(
            "SELECT * FROM activity WHERE project_id=? AND (? IS NULL OR origin=?) "
            "AND (?=0 OR result='failed') AND (? IS NULL OR at>=?) AND (? IS NULL OR seq<?) "
            "AND (? IS NULL OR request_id=?) ORDER BY seq DESC LIMIT ?",
            (project_id, origin, origin, failed, since, since, before, before, request_id, request_id, limit))
        return [{**dict(r), "details": loads_json(r["details"], {})} for r in rows]
