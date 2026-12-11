"""Local UI operations for project archives and full backups."""
from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.api.deps import Container, get_container
from app.api.work_routes import _open_folder_in_explorer
from app.core.errors import AppError
from app.services import native_dialog, outputs
from app.services.backup_service import BackupService, backup_directory
from app.services.project_archive import ProjectArchive

router = APIRouter(prefix="/api/v1", tags=["backup"])
App = Annotated[Container, Depends(get_container)]


def _backup(request: Request) -> BackupService:
    return request.app.state.backup


Backups = Annotated[BackupService, Depends(_backup)]


def _destination(c: Container) -> Path:
    return backup_directory(c.paths, c.settings.get_all()["backup_dir"])


class Duplicate(BaseModel):
    copy_takes: bool = False


class ArchiveDestination(BaseModel):
    directory: str = Field(default="", max_length=1024)


class ArchivePath(BaseModel):
    path: str = Field(min_length=1, max_length=1024)


class BackupToken(BaseModel):
    token: str = Field(min_length=1, max_length=200)


class Preferences(BaseModel):
    backup_dir: str | None = Field(default=None, max_length=1024)
    daily_backup_keep: int | None = Field(default=None, ge=1, le=365, strict=True)


@router.post("/projects/{project_id}/duplicate")
def duplicate_project(project_id: str, body: Duplicate, c: App) -> dict:
    return ProjectArchive(c.db, c.paths).duplicate(project_id, copy_takes=body.copy_takes)


@router.post("/projects/{project_id}/archive")
def project_zip(project_id: str, body: ArchiveDestination, c: App) -> dict:
    directory = c.paths.backup_destination(body.directory or c.settings.get_all()["backup_dir"])
    path = ProjectArchive(c.db, c.paths).export(project_id, directory)
    outputs.remember(path)
    return {"path": str(path)}


@router.post("/projects/from-archive")
def import_project(body: ArchivePath, c: App) -> dict:
    path = Path(body.path)
    if not path.is_absolute() or path.suffix.lower() != ".zip":
        raise AppError("archive_invalid", status=422)
    return ProjectArchive(c.db, c.paths).import_zip(path)


class ChooseStart(BaseModel):
    start: str = Field(default="", max_length=1024)


@router.post("/backups/choose/{kind}", include_in_schema=False)
def choose(kind: Literal["folder", "zip"], c: App, body: ChooseStart | None = None) -> dict:
    try:
        language = c.settings.get_all()["language"]
        # Q-12b: open where the current setting points, not in Downloads.
        start = body.start if body else ""
        return {"path": native_dialog.choose(
            "folder" if kind == "folder" else "file", "zip", start=start, lang=language,
        )}
    except OSError as exc:
        raise AppError("unsupported_platform", status=501) from exc


@router.get("/backups")
def list_backups(c: App, backup: Backups) -> dict:
    settings = c.settings.get_all()
    directory = c.paths.backup_destination(settings["backup_dir"])
    return {**backup.list(directory), "directory": str(directory), "backup_dir": settings["backup_dir"],
            "daily_backup_keep": settings["daily_backup_keep"]}


@router.patch("/backups/preferences")
def preferences(body: Preferences, c: App) -> dict:
    changes = body.model_dump(exclude_none=True)
    if "backup_dir" in changes:
        backup_directory(c.paths, changes["backup_dir"])
    saved = c.settings.update(changes)
    return {"backup_dir": saved["backup_dir"], "daily_backup_keep": saved["daily_backup_keep"]}


@router.post("/backups/open-folder", include_in_schema=False)
def open_folder(c: App) -> dict:
    folder = _destination(c)
    folder.mkdir(parents=True, exist_ok=True)
    _open_folder_in_explorer(folder)
    return {"path": str(folder)}


@router.get("/backups/estimate")
def estimate(backup: Backups) -> dict:
    return {"bytes": backup.estimate()}


@router.get("/backups/progress")
def progress(backup: Backups) -> dict:
    return {"progress": backup.progress}


@router.post("/backups")
def create_backup(c: App, backup: Backups) -> dict:
    result = backup.create(_destination(c))
    outputs.remember(result["path"])
    return result


@router.delete("/backups/restore", include_in_schema=False)
def cancel_restore(backup: Backups) -> dict:
    backup.cancel()
    return {"pending": None}


@router.post("/backups/{name}/restore", include_in_schema=False)
def reserve_restore(name: str, body: BackupToken, c: App, backup: Backups) -> dict:
    backup.reserve(_destination(c), name, body.token)
    return {"pending": name}


@router.delete("/backups/{name}", include_in_schema=False)
def delete_backup(name: str, token: str, c: App, backup: Backups) -> dict:
    backup.delete(_destination(c), name, token)
    return {"name": name}
