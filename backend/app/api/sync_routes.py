"""Projects, the source script, import and write-back (docs/ARCHITECTURE.md chapter 6)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import Container, get_container
from app.core.errors import AppError
from app.services import repo
from app.services.script_export import export_project_script
from app.sources.csv_source import SourceReadError

router = APIRouter(prefix="/api/v1")
Kind = Literal["google", "xlsx", "ods", "csv"]


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)


def _with_folder_path(c: Container, project: dict[str, Any]) -> dict[str, Any]:
    return {**project, "folder_path": str((c.paths.projects_dir / project["folder_name"]).resolve())}


@router.get("/projects")
def list_projects(c: Container = Depends(get_container)) -> list[dict[str, Any]]:
    with c.db.readonly() as conn:
        rows = conn.execute(
            "SELECT p.*, s.kind AS source_kind, s.display_name AS source_name FROM projects p "
            "LEFT JOIN sources s ON s.project_id = p.id WHERE p.deleted_at IS NULL "
            "ORDER BY COALESCE(p.last_opened_at, p.created_at) DESC").fetchall()
    return [_with_folder_path(c, dict(r)) for r in rows]


@router.post("/projects")
def create_project(body: ProjectCreate, c: Container = Depends(get_container)) -> dict[str, Any]:
    with c.db.transaction() as conn:
        return _with_folder_path(c, repo.create_project(conn, body.name.strip()))


@router.get("/projects/{project_id}")
def get_project(project_id: str, c: Container = Depends(get_container)) -> dict[str, Any]:
    with c.db.readonly() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ? AND deleted_at IS NULL", (project_id,)).fetchone()
    if row is None:
        raise AppError("not_found", status=404, params={"what": "project"})
    return {**_with_folder_path(c, dict(row)), "source": c.sync.source(project_id)}


class SourceInspect(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Kind
    locator: str = Field(min_length=1, max_length=2000)


@router.post("/sources/inspect")
def inspect_source(body: SourceInspect, c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.sync.inspect(body.kind, body.locator)


class SourceConnect(SourceInspect):
    tab_name: str = ""
    id_prefix: str = Field(default="", max_length=40)


@router.post("/sources/import/preview")
def import_preview_new(body: SourceConnect, c: Container = Depends(get_container)) -> dict[str, Any]:
    try:
        return c.sync.import_preview_new(body.kind, body.locator, body.tab_name, body.id_prefix)
    except SourceReadError as exc:
        raise AppError(exc.code, status=400, params=exc.params) from exc


class ProjectFromSource(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    preview_id: str


@router.post("/projects/from-source")
def create_project_from_source(body: ProjectFromSource, c: Container = Depends(get_container)) -> dict[str, Any]:
    result = c.sync.create_project_from_preview(body.name, body.preview_id)
    result["project"] = _with_folder_path(c, result["project"])
    return result


@router.put("/projects/{project_id}/source")
def connect_source(project_id: str, body: SourceConnect, c: Container = Depends(get_container)) -> dict[str, Any]:
    try:
        return c.sync.connect(project_id, body.kind, body.locator, body.tab_name, body.id_prefix)
    except SourceReadError as exc:
        raise AppError(exc.code, status=400, params=exc.params) from exc


@router.delete("/projects/{project_id}/source")
def disconnect_source(project_id: str, c: Container = Depends(get_container)) -> dict[str, Any]:
    c.sync.disconnect(project_id)
    return {"ok": True}


class Apply(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preview_id: str
    choices: dict[str, Literal["source", "app"]] = {}
    reorder_rows: bool = True
    verify_snapshot: bool = False


@router.post("/projects/{project_id}/import/preview")
def import_preview(project_id: str, c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.sync.import_preview(project_id)


@router.post("/projects/{project_id}/import/apply")
def import_apply(project_id: str, body: Apply, c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.sync.import_apply(project_id, body.preview_id, body.choices, verify=body.verify_snapshot)


class WritebackPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reorder_rows: bool = True


@router.post("/projects/{project_id}/writeback/preview")
def writeback_preview(project_id: str, body: WritebackPreview | None = None, c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.sync.writeback_preview(project_id, reorder_rows=(body or WritebackPreview()).reorder_rows)


@router.post("/projects/{project_id}/writeback/apply")
def writeback_apply(project_id: str, body: Apply, c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.sync.writeback_apply(project_id, body.preview_id, body.choices, reorder_rows=body.reorder_rows)


class ScriptExport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: Literal["csv", "xlsx", "google"]
    path: str = Field(default="", max_length=2000)
    title: str = Field(default="", max_length=200)
    connect_as_source: bool = False
    overwrite: bool = False


@router.post("/projects/{project_id}/script/export")
def export_script(project_id: str, body: ScriptExport, c: Container = Depends(get_container)) -> dict[str, Any]:
    """Save the project's script as CSV, Excel (.xlsx) or a new Google Spreadsheet (stage 5a: E-2 to E-5)."""
    with c.sync.source_operation(project_id):
        return export_project_script(
            c.db,
            c.paths,
            c.settings,
            c.sync,
            project_id=project_id,
            fmt=body.format,
            path=body.path,
            title=body.title,
            connect_as_source=body.connect_as_source,
            overwrite=body.overwrite,
        )


# --- Google sign-in (decision 3-2a) ------------------------------------------------------------


@router.get("/google/status")
def google_status(c: Container = Depends(get_container)) -> dict[str, Any]:
    return {**c.sync.google_auth.info(), "writeback_enabled": c.settings.get_all()["writeback_enabled"]}


class ClientSecret(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(min_length=1, max_length=2000)


@router.post("/google/client-secret")
def google_client_secret(body: ClientSecret, c: Container = Depends(get_container)) -> dict[str, Any]:
    try:
        c.sync.google_auth.save_client_secret(Path(body.path))
    except SourceReadError as exc:
        raise AppError(exc.code, status=400) from exc
    return c.sync.google_auth.info()


@router.post("/google/sign-in")
def google_sign_in(c: Container = Depends(get_container)) -> dict[str, Any]:
    try:
        c.sync.google_auth.start_sign_in(write=c.settings.get_all()["writeback_enabled"])
    except SourceReadError as exc:
        raise AppError(exc.code, status=400) from exc
    return c.sync.google_auth.info()


@router.post("/google/sign-out")
def google_sign_out(c: Container = Depends(get_container)) -> dict[str, Any]:
    c.sync.google_auth.sign_out()
    return c.sync.google_auth.info()
