"""Shared FastAPI route dependencies, path checks, and compatibility proxies."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import HTTPException, Request

from app.core.i18n import bi
from app.core.security import collect_allowed_roots, is_path_within_roots
from app.services.waveform_service import get_or_compute_waveform

AUDIO_EXTS = {".wav", ".flac", ".mp3", ".m4a", ".ogg", ".opus"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
MODEL_EXTS = {".safetensors", ".pt", ".pth"}

# backend/ directory (deps.py -> api -> app -> backend)
BACKEND_DIR = Path(__file__).resolve().parents[2]


def studio_ctx(request: Request):
    return request.app.state.studio


def ensure_project_exists(repo, project_id: str) -> dict[str, Any]:
    project = repo.get_project(project_id)
    if not project:
        raise HTTPException(
            status_code=404,
            detail=bi("プロジェクトが見つかりません。", "Project not found."),
        )
    return project


def is_allowed_or_recent_path(
    st,
    target: Path,
    *,
    match_parent_of_recent: bool = False,
    match_target_parent_with_recent_parent: bool = False,
) -> bool:
    allowed_roots = collect_allowed_roots(st.paths.user_data_dir, st.repo.get_app_settings())
    if is_path_within_roots(target, allowed_roots):
        return True
    for recent in st.recent_export_paths:
        if target == recent:
            return True
        if match_parent_of_recent and target == recent.parent:
            return True
        if match_target_parent_with_recent_parent and target.parent == recent.parent:
            return True
    return False


def authorize_picked_parents(st, picked_paths: list[str]) -> None:
    if not picked_paths:
        return
    settings = st.repo.get_app_settings()
    roots = list(settings.get("allowed_asset_roots") or [])
    changed = False
    for p_str in picked_paths:
        p = Path(p_str)
        parent_str = str(p.resolve() if p.is_dir() else p.parent.resolve())
        if parent_str not in roots:
            roots.append(parent_str)
            changed = True
    if changed:
        st.repo.update_app_settings({"allowed_asset_roots": roots})


def write_bytes_atomic(dest: Path, data: bytes) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_dest = dest.with_suffix(dest.suffix + ".tmp")
    tmp_dest.write_bytes(data)
    tmp_dest.replace(dest)


def compute_waveform_response(
    ctx,
    file_path: Path,
    *,
    points: int,
    check_within_user_data: bool = False,
) -> dict[str, Any]:
    if check_within_user_data and not is_path_within_roots(file_path, [ctx.paths.user_data_dir]):
        raise HTTPException(
            status_code=403,
            detail=bi("許可されていないパスへのアクセスです。", "Access to path is not allowed."),
        )
    try:
        return get_or_compute_waveform(ctx.paths, file_path, points=points)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# Dynamic lookups through app.api.routes preserve test monkeypatch targets.
def call_open_native_picker(**kwargs: Any) -> dict[str, Any]:
    import app.api.routes as routes_mod

    return routes_mod.open_native_picker(**kwargs)


def call_reveal_in_explorer(target: Path) -> None:
    import app.api.routes as routes_mod

    routes_mod.reveal_in_explorer(target)


def call_schedule_server_restart(**kwargs: Any) -> dict[str, Any]:
    import app.api.routes as routes_mod

    return routes_mod.schedule_server_restart(**kwargs)
