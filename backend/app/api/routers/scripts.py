"""Tabular script import/export, CSV template, mapping presets, and import sources routes."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response

from app.api.deps import (
    call_open_native_picker,
    ensure_project_exists,
    studio_ctx,
    write_bytes_atomic,
)
from app.api.schemas import (
    ExportCsvRequest,
    ImportMappingCreate,
    TabularImportCommitRequest,
    TabularImportPreviewRequest,
)
from app.core.i18n import bi
from app.core.security import sanitize_filename_segment
from app.services.tabular_import_service import (
    BUILTIN_IMPORT_MAPPINGS,
    build_csv_template,
    commit_tabular_import,
    export_project_to_csv,
    preview_tabular_import,
)

router = APIRouter()


@router.post("/projects/{project_id}/import/preview")
def preview_project_tabular_import(
    request: Request, project_id: str, body: TabularImportPreviewRequest
) -> dict[str, Any]:
    st = studio_ctx(request)
    try:
        return preview_tabular_import(
            st.repo,
            project_id,
            raw_text=body.raw_text,
            file_content_base64=body.file_content_base64,
            rows=body.rows,
            encoding=body.encoding,
            delimiter=body.delimiter,
            format_type=body.format_type,
            header_row_index=body.header_row_index,
            column_mappings=(
                [m.model_dump() for m in body.column_mappings]
                if body.column_mappings is not None
                else None
            ),
            preset_id=body.preset_id,
            duplicate_policy=body.duplicate_policy,
            unknown_character_actions=body.unknown_character_actions,
            default_character_ids=body.default_character_ids,
            zero_pad_numeric_ids=body.zero_pad_numeric_ids,
            source_meta=body.source_meta.model_dump() if body.source_meta else None,
            match_import_source_id=body.match_import_source_id,
            source_match_mode=body.source_match_mode,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/projects/{project_id}/import/commit", status_code=201)
def commit_project_tabular_import(
    request: Request, project_id: str, body: TabularImportCommitRequest
) -> dict[str, Any]:
    st = studio_ctx(request)
    try:
        return commit_tabular_import(
            st.repo,
            project_id,
            raw_text=body.raw_text,
            file_content_base64=body.file_content_base64,
            rows=body.rows,
            encoding=body.encoding,
            delimiter=body.delimiter,
            format_type=body.format_type,
            header_row_index=body.header_row_index,
            column_mappings=(
                [m.model_dump() for m in body.column_mappings]
                if body.column_mappings is not None
                else None
            ),
            preset_id=body.preset_id,
            duplicate_policy=body.duplicate_policy,
            unknown_character_actions=body.unknown_character_actions,
            default_character_ids=body.default_character_ids,
            zero_pad_numeric_ids=body.zero_pad_numeric_ids,
            source_meta=body.source_meta.model_dump() if body.source_meta else None,
            match_import_source_id=body.match_import_source_id,
            source_match_mode=body.source_match_mode,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/projects/{project_id}/export-csv")
def export_project_csv_route(
    request: Request, project_id: str, body: ExportCsvRequest
) -> dict[str, Any]:
    st = studio_ctx(request)
    project = ensure_project_exists(st.repo, project_id)
    try:
        csv_text, meta = export_project_to_csv(
            st.repo,
            project_id,
            format_type=body.format_type,
            escape_csv_formulas=body.escape_csv_formulas,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    ts = datetime.now().astimezone().strftime("%y%m%d_%H%M%S")
    default_name = (
        body.suggested_filename
        or f"{sanitize_filename_segment(project['name'], fallback='script', max_length=60)}_{body.format_type}_{ts}.csv"
    )
    safe_name = sanitize_filename_segment(default_name, fallback="script.csv", max_length=160)
    if not safe_name.lower().endswith(".csv"):
        safe_name = f"{safe_name}.csv"

    if body.use_native_dialog:
        default_dir = (st.paths.exports_dir / "scripts").resolve()
        default_dir.mkdir(parents=True, exist_ok=True)
        try:
            res = call_open_native_picker(
                kind="save_csv",
                title=bi("CSV 台本を保存", "Save CSV Script"),
                initial_dir=str(default_dir),
                initial_file=safe_name,
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        picked_paths: list[str] = list(res.get("paths") or [])
        if res.get("cancelled") or not picked_paths:
            return {"cancelled": True, "saved_path": None, **meta}
        dest = Path(picked_paths[0]).expanduser().resolve()
        write_bytes_atomic(dest, csv_text.encode("utf-8"))
        st.recent_export_paths.add(dest)
        return {
            "cancelled": False,
            "saved_path": str(dest),
            "filename": dest.name,
            **meta,
        }

    return {
        "cancelled": False,
        "filename": safe_name,
        "csv_content": csv_text,
        **meta,
    }


@router.get("/import/csv-template")
def download_csv_template(
    request: Request, format: str = Query(default="wide", pattern="^(wide|long)$")
) -> Response:
    st = studio_ctx(request)
    chars = st.repo.list_characters(include_archived=False)
    csv_text = build_csv_template(chars, format_type=format)
    return Response(
        content=csv_text.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="irodori_script_template_{format}.csv"'
        },
    )


@router.get("/import-mappings")
def list_import_mappings(request: Request) -> list[dict[str, Any]]:
    db_items = studio_ctx(request).repo.list_import_mappings()
    return [*BUILTIN_IMPORT_MAPPINGS, *db_items]


@router.post("/import-mappings", status_code=201)
def create_import_mapping(request: Request, body: ImportMappingCreate) -> dict[str, Any]:
    return studio_ctx(request).repo.create_import_mapping(body.model_dump())


@router.delete("/import-mappings/{mapping_id}")
def delete_import_mapping(request: Request, mapping_id: str) -> dict[str, Any]:
    if any(b["id"] == mapping_id for b in BUILTIN_IMPORT_MAPPINGS):
        raise HTTPException(
            status_code=400,
            detail=bi(
                "ビルトインのマッピングプリセットは削除できません。",
                "Built-in mapping presets cannot be deleted.",
            ),
        )
    if not studio_ctx(request).repo.delete_import_mapping(mapping_id):
        raise HTTPException(
            status_code=404,
            detail=bi("マッピングプリセットが見つかりません。", "Mapping preset not found."),
        )
    return {"deleted": True}


@router.get("/projects/{project_id}/import-sources")
def list_project_import_sources(request: Request, project_id: str) -> list[dict[str, Any]]:
    st = studio_ctx(request)
    ensure_project_exists(st.repo, project_id)
    return st.repo.list_project_import_sources(project_id)
