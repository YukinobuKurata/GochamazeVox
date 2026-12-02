"""Project audio batch export routes."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from app.api.deps import studio_ctx
from app.api.schemas import AudioExportRequest
from app.core.security import DiskSpaceError, collect_allowed_roots, is_path_within_roots
from app.services.export_service import (
    execute_project_audio_export,
    preview_project_audio_export,
)

router = APIRouter()


@router.post("/projects/{project_id}/export-audio/preview")
def preview_audio_export_route(
    request: Request, project_id: str, body: AudioExportRequest
) -> dict[str, Any]:
    st = studio_ctx(request)
    try:
        return preview_project_audio_export(
            st.repo,
            st.paths,
            project_id,
            selection_mode=body.selection_mode,
            character_ids=body.character_ids,
            categories=body.categories,
            dialogue_character_ids=body.dialogue_character_ids,
            filename_template=body.filename_template,
            output_dir=body.output_dir,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/projects/{project_id}/export-audio")
def execute_audio_export_route(
    request: Request, project_id: str, body: AudioExportRequest
) -> dict[str, Any]:
    st = studio_ctx(request)
    try:
        result = execute_project_audio_export(
            st.repo,
            st.paths,
            project_id,
            selection_mode=body.selection_mode,
            character_ids=body.character_ids,
            categories=body.categories,
            dialogue_character_ids=body.dialogue_character_ids,
            filename_template=body.filename_template,
            output_dir=body.output_dir,
            include_json_manifest=body.include_json_manifest,
            include_csv_manifest=body.include_csv_manifest,
            escape_csv_formulas=body.escape_csv_formulas,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DiskSpaceError as exc:
        raise HTTPException(status_code=507, detail=str(exc)) from exc
    # Ensure custom export directory can be opened via /system/open-folder
    out_dir_str = result.get("output_dir")
    if out_dir_str:
        out_dir_path = Path(out_dir_str).expanduser().resolve()
        st.recent_export_paths.add(out_dir_path)
        settings = st.repo.get_app_settings()
        allowed_roots = collect_allowed_roots(st.paths.user_data_dir, settings)
        if not is_path_within_roots(out_dir_path, allowed_roots):
            roots = list(settings.get("allowed_asset_roots") or [])
            if str(out_dir_path) not in roots:
                roots.append(str(out_dir_path))
                st.repo.update_app_settings({"allowed_asset_roots": roots})
    return result
