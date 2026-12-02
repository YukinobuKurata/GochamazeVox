"""Project CRUD, import/export JSON, duplicate, and output folder routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from app.api.deps import call_reveal_in_explorer, ensure_project_exists, studio_ctx
from app.api.schemas import (
    ProjectCreate,
    ProjectDuplicateRequest,
    ProjectImportRequest,
    ProjectUpdate,
)
from app.core.i18n import bi
from app.core.security import is_path_within_roots
from app.services.shortcut_service import ensure_projects_export_shortcut
from app.services.staleness_service import scan_staleness

router = APIRouter()


@router.get("/projects")
def list_projects(request: Request, include_archived: bool = False) -> list[dict[str, Any]]:
    return studio_ctx(request).repo.list_projects(include_archived=include_archived)


@router.post("/projects", status_code=201)
def create_project(request: Request, body: ProjectCreate) -> dict[str, Any]:
    return studio_ctx(request).repo.create_project(body.model_dump())


@router.post("/projects/import", status_code=201)
def import_project(request: Request, body: ProjectImportRequest) -> dict[str, Any]:
    try:
        return studio_ctx(request).repo.import_project(
            body.payload, name_override=body.name_override
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/projects/{project_id}")
def get_project(request: Request, project_id: str) -> dict[str, Any]:
    return ensure_project_exists(studio_ctx(request).repo, project_id)


@router.patch("/projects/{project_id}")
def update_project(request: Request, project_id: str, body: ProjectUpdate) -> dict[str, Any]:
    patch = body.model_dump(exclude_unset=True)
    if "name" in patch and (patch["name"] is None or not str(patch["name"]).strip()):
        raise HTTPException(
            status_code=400,
            detail=bi("プロジェクト名を入力してください。", "Enter a project name."),
        )
    proj = studio_ctx(request).repo.update_project(project_id, patch)
    if not proj:
        raise HTTPException(
            status_code=404,
            detail=bi("プロジェクトが見つかりません。", "Project not found."),
        )
    if "default_settings" in patch:
        scan_staleness(studio_ctx(request).repo, project_id=project_id, sync_flags=True)
    return proj


@router.delete("/projects/{project_id}")
def delete_project(request: Request, project_id: str) -> dict[str, Any]:
    if not studio_ctx(request).repo.delete_project(project_id):
        raise HTTPException(
            status_code=404,
            detail=bi("プロジェクトが見つかりません。", "Project not found."),
        )
    return {"deleted": True}


@router.get("/projects/{project_id}/export")
def export_project(request: Request, project_id: str) -> dict[str, Any]:
    exported = studio_ctx(request).repo.export_project(project_id)
    if not exported:
        raise HTTPException(
            status_code=404,
            detail=bi("プロジェクトが見つかりません。", "Project not found."),
        )
    return exported


@router.post("/projects/{project_id}/open-output-folder")
def open_project_output_folder(request: Request, project_id: str) -> dict[str, Any]:
    st = studio_ctx(request)
    ensure_project_exists(st.repo, project_id)
    takes_root = st.paths.takes_dir.resolve()
    target = (takes_root / project_id).resolve()
    if not is_path_within_roots(target, [takes_root]):
        raise HTTPException(
            status_code=403,
            detail=bi("許可されていない出力パスです。", "Output path is not allowed."),
        )
    created = False
    if not target.exists():
        target.mkdir(parents=True, exist_ok=True)
        created = True
        ensure_projects_export_shortcut(target, st.paths.exports_dir / "projects")
    is_empty = not any(p for p in target.iterdir() if p.suffix.lower() != ".lnk")
    call_reveal_in_explorer(target)
    return {"opened": str(target), "created": created, "is_empty": is_empty}


@router.post("/projects/{project_id}/duplicate", status_code=201)
def duplicate_project(
    request: Request, project_id: str, body: ProjectDuplicateRequest | None = None
) -> dict[str, Any]:
    name_override = body.name if body else None
    if name_override is not None and not name_override.strip():
        raise HTTPException(
            status_code=400,
            detail=bi("プロジェクト名を入力してください。", "Enter a project name."),
        )
    duplicated = studio_ctx(request).repo.duplicate_project(
        project_id, name_override=name_override
    )
    if not duplicated:
        raise HTTPException(
            status_code=404,
            detail=bi("プロジェクトが見つかりません。", "Project not found."),
        )
    return duplicated
