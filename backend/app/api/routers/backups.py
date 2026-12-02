"""Backup and restore routes (Phase 5A)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from app.api.deps import (
    authorize_picked_parents,
    call_open_native_picker,
    is_allowed_or_recent_path,
    studio_ctx,
)
from app.api.schemas import (
    FullBackupRequest,
    InspectBackupRequest,
    ProjectBackupRequest,
    RestoreFullBackupRequest,
    RestoreProjectBackupRequest,
)
from app.core.i18n import bi
from app.core.security import DiskSpaceError, ZipSecurityError
from app.services.backup_service import (
    create_full_backup,
    create_project_backup,
    delete_backup,
    estimate_backup_sizes,
    inspect_backup_zip,
    list_backups,
    restore_full_backup,
    restore_project_backup,
    run_daily_auto_backup_if_needed,
)

router = APIRouter()


@router.get("/backups")
def list_backups_route(request: Request) -> dict[str, Any]:
    st = studio_ctx(request)
    settings = st.repo.get_app_settings()
    return {
        "backups_dir": str(st.paths.backups_dir),
        "backups": list_backups(st.paths),
        "estimate": estimate_backup_sizes(st.paths),
        "auto_backup_enabled": bool(settings.get("auto_backup_enabled", True)),
        "auto_backup_retention": int(settings.get("auto_backup_retention", 10) or 10),
    }


@router.post("/backups/full", status_code=201)
def create_full_backup_route(request: Request, body: FullBackupRequest) -> dict[str, Any]:
    st = studio_ctx(request)
    dest_dir = Path(body.destination_dir) if body.destination_dir else None
    try:
        res = create_full_backup(
            db=st.db,
            paths=st.paths,
            repo=st.repo,
            include_audio=body.include_audio,
            note=body.note,
            destination_dir=dest_dir,
        )
        st.recent_export_paths.add(Path(res["path"]).resolve())
        return res
    except DiskSpaceError as exc:
        raise HTTPException(status_code=507, detail=str(exc)) from exc
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/backups/projects/{project_id}", status_code=201)
def create_project_backup_route(
    request: Request, project_id: str, body: ProjectBackupRequest
) -> dict[str, Any]:
    st = studio_ctx(request)
    dest_dir = Path(body.destination_dir) if body.destination_dir else None
    try:
        res = create_project_backup(
            db=st.db,
            paths=st.paths,
            repo=st.repo,
            project_id=project_id,
            include_audio=body.include_audio,
            note=body.note,
            destination_dir=dest_dir,
        )
        st.recent_export_paths.add(Path(res["path"]).resolve())
        return res
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DiskSpaceError as exc:
        raise HTTPException(status_code=507, detail=str(exc)) from exc
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/backups/inspect")
def inspect_backup_route(request: Request, body: InspectBackupRequest) -> dict[str, Any]:
    st = studio_ctx(request)
    raw_path = body.zip_path
    if body.use_native_dialog and not raw_path:
        res = call_open_native_picker(
            kind="open_zip",
            title=bi("復元するバックアップ ZIP ファイルを選択", "Select Backup ZIP File to Restore"),
            initial_dir=str(st.paths.backups_dir),
        )
        picked = list(res.get("paths") or [])
        if res.get("cancelled") or not picked:
            return {"cancelled": True}
        raw_path = picked[0]
        # Authorize picked parent so follow-up restore call is allowed
        authorize_picked_parents(st, [raw_path])
    if not raw_path:
        raise HTTPException(
            status_code=400,
            detail=bi(
                "検証するバックアップ ZIP のパスを指定してください。",
                "Specify the backup ZIP path to inspect.",
            ),
        )
    target = Path(raw_path).expanduser().resolve()
    if not is_allowed_or_recent_path(st, target, match_target_parent_with_recent_parent=True):
        raise HTTPException(
            status_code=403,
            detail=bi(
                "許可されたディレクトリ外の ZIP ファイルは検証できません。ファイル選択ダイアログを使用するか user-data/backups 内に配置してください。",
                "Cannot inspect ZIP files outside allowed directories. Use the file picker or place the file inside user-data/backups.",
            ),
        )
    try:
        return {"cancelled": False, **inspect_backup_zip(target)}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ZipSecurityError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/backups/restore/full")
def restore_full_backup_route(request: Request, body: RestoreFullBackupRequest) -> dict[str, Any]:
    st = studio_ctx(request)
    if not body.confirm:
        raise HTTPException(
            status_code=400,
            detail=bi(
                "全体復元を実行するには confirm=true を明示指定してください。",
                "Full restore requires explicit confirm=true.",
            ),
        )
    target = Path(body.zip_path).expanduser().resolve()
    if not is_allowed_or_recent_path(st, target, match_target_parent_with_recent_parent=True):
        raise HTTPException(
            status_code=403,
            detail=bi("許可されていないディレクトリの ZIP です。", "ZIP file is outside allowed directories."),
        )
    running = int(st.queue.get_summary().get("running", 0))
    if running > 0:
        raise HTTPException(
            status_code=409,
            detail=bi(
                "音声生成ジョブが実行中のため全体復元を実行できません。生成完了後に再実行してください。",
                "Cannot run full restore while voice generation jobs are running. Retry after they finish.",
            ),
        )
    try:
        return restore_full_backup(
            zip_path=target,
            db=st.db,
            paths=st.paths,
            repo=st.repo,
            running_jobs=running,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DiskSpaceError as exc:
        raise HTTPException(status_code=507, detail=str(exc)) from exc
    except (ZipSecurityError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/backups/restore/project", status_code=201)
def restore_project_backup_route(
    request: Request, body: RestoreProjectBackupRequest
) -> dict[str, Any]:
    st = studio_ctx(request)
    target = Path(body.zip_path).expanduser().resolve()
    if not is_allowed_or_recent_path(st, target, match_target_parent_with_recent_parent=True):
        raise HTTPException(
            status_code=403,
            detail=bi("許可されていないディレクトリの ZIP です。", "ZIP file is outside allowed directories."),
        )
    try:
        return restore_project_backup(
            zip_path=target,
            db=st.db,
            paths=st.paths,
            repo=st.repo,
            name_override=body.name_override,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DiskSpaceError as exc:
        raise HTTPException(status_code=507, detail=str(exc)) from exc
    except (ZipSecurityError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/backups/auto-run")
def run_auto_backup_route(request: Request) -> dict[str, Any]:
    st = studio_ctx(request)
    try:
        return run_daily_auto_backup_if_needed(db=st.db, paths=st.paths, repo=st.repo)
    except DiskSpaceError as exc:
        raise HTTPException(status_code=507, detail=str(exc)) from exc


@router.delete("/backups/{filename}")
def delete_backup_route(request: Request, filename: str) -> dict[str, Any]:
    st = studio_ctx(request)
    try:
        return delete_backup(st.paths, filename)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
