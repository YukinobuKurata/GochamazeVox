"""Reading dictionaries, entries, assignments, conflicts, impact scans, and tabular I/O routes."""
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
    DictionaryAssignmentsUpdate,
    DictionaryCreate,
    DictionaryDuplicateRequest,
    DictionaryEntryBulkRequest,
    DictionaryEntryCreate,
    DictionaryEntryUpdate,
    DictionaryExportTabularRequest,
    DictionaryImpactScanRequest,
    DictionaryImportRequest,
    DictionaryPreviewRequest,
    DictionaryTabularImportCommitRequest,
    DictionaryTabularImportPreviewRequest,
    DictionaryUpdate,
)
from app.core.i18n import bi
from app.core.security import sanitize_filename_segment
from app.services.dictionary_impact_service import scan_dictionary_impact
from app.services.dictionary_service import (
    apply_dictionary_rules,
    detect_rule_conflicts,
    detect_surface_duplicates,
)
from app.services.dictionary_tabular_service import (
    build_dictionary_csv_template,
    commit_dictionary_tabular_import,
    export_dictionary_to_tabular,
    preview_dictionary_tabular_import,
)

router = APIRouter()


@router.get("/dictionaries")
def list_dictionaries(
    request: Request, include_archived: bool = Query(default=False)
) -> list[dict[str, Any]]:
    return studio_ctx(request).repo.list_dictionaries(include_archived=include_archived)


@router.post("/dictionaries", status_code=201)
def create_dictionary(request: Request, body: DictionaryCreate) -> dict[str, Any]:
    try:
        return studio_ctx(request).repo.create_dictionary(body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/dictionaries/conflicts")
def list_dictionary_conflicts(
    request: Request,
    project_id: str | None = Query(default=None),
    preset_id: str | None = Query(default=None),
    dictionary_id: str | None = Query(default=None),
) -> dict[str, Any]:
    explicit_ids = [dictionary_id] if dictionary_id else None
    rules, _ = studio_ctx(request).repo.load_effective_dictionary_rules(
        project_id=project_id,
        preset_id=preset_id,
        explicit_dictionary_ids=explicit_ids,
    )
    conflicts = detect_rule_conflicts(rules)
    duplicates = detect_surface_duplicates(rules)
    return {
        "conflict_count": len(conflicts),
        "duplicate_count": len(duplicates),
        "conflicts": [
            {
                "surface": c.surface,
                "tier": c.tier,
                "priority": c.priority,
                "candidates": c.candidates,
            }
            for c in conflicts
        ],
        "duplicates": duplicates,
    }


@router.get("/dictionaries/export")
def export_all_dictionaries(request: Request) -> dict[str, Any]:
    return studio_ctx(request).repo.export_all_dictionaries()


@router.post("/dictionaries/import", status_code=201)
def import_dictionaries(request: Request, body: DictionaryImportRequest) -> dict[str, Any]:
    try:
        return studio_ctx(request).repo.import_dictionaries(
            body.payload,
            target_dictionary_id=body.target_dictionary_id,
            mode=body.mode,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/dictionaries/impact-scan")
def scan_dictionary_impact_route(
    request: Request, body: DictionaryImpactScanRequest
) -> dict[str, Any]:
    return scan_dictionary_impact(
        studio_ctx(request).repo,
        project_id=body.project_id,
        sync_flags=body.sync_flags,
        include_acknowledged=body.include_acknowledged,
    )


@router.get("/dictionaries/csv-template")
def download_dictionary_csv_template() -> Response:
    content = build_dictionary_csv_template()
    return Response(
        content=content.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="irodori_dictionary_template.csv"'
        },
    )


@router.post("/dictionaries/import-tabular/preview")
def preview_dictionary_tabular_route(
    request: Request, body: DictionaryTabularImportPreviewRequest
) -> dict[str, Any]:
    try:
        return preview_dictionary_tabular_import(
            studio_ctx(request).repo,
            raw_text=body.raw_text,
            file_content_base64=body.file_content_base64,
            rows=body.rows,
            encoding=body.encoding,
            delimiter=body.delimiter,
            header_row_index=body.header_row_index,
            column_mappings=[m.model_dump() for m in body.column_mappings]
            if body.column_mappings
            else None,
            target_dictionary_id=body.target_dictionary_id,
            mode=body.mode,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/dictionaries/import-tabular/commit", status_code=201)
def commit_dictionary_tabular_route(
    request: Request, body: DictionaryTabularImportCommitRequest
) -> dict[str, Any]:
    try:
        return commit_dictionary_tabular_import(
            studio_ctx(request).repo,
            raw_text=body.raw_text,
            file_content_base64=body.file_content_base64,
            rows=body.rows,
            encoding=body.encoding,
            delimiter=body.delimiter,
            header_row_index=body.header_row_index,
            column_mappings=[m.model_dump() for m in body.column_mappings]
            if body.column_mappings
            else None,
            target_dictionary_id=body.target_dictionary_id,
            new_dictionary_name=body.new_dictionary_name,
            new_dictionary_scope=body.new_dictionary_scope,
            mode=body.mode,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/dictionaries/preview")
def preview_dictionary(request: Request, body: DictionaryPreviewRequest) -> dict[str, Any]:
    rules, excluded = studio_ctx(request).repo.load_effective_dictionary_rules(
        project_id=body.project_id,
        preset_id=body.preset_id,
        explicit_dictionary_ids=body.dictionary_ids,
    )
    res = apply_dictionary_rules(
        body.text, rules, excluded_entry_ids=excluded, enabled=body.enabled
    )
    return res.to_dict()


@router.patch("/dictionaries/{dictionary_id}")
def update_dictionary(
    request: Request, dictionary_id: str, body: DictionaryUpdate
) -> dict[str, Any]:
    repo = studio_ctx(request).repo
    try:
        updated = repo.update_dictionary(
            dictionary_id, body.model_dump(exclude_unset=True)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(status_code=404, detail=bi("辞書が見つかりません。", "Dictionary not found."))
    impact = scan_dictionary_impact(repo, sync_flags=True, include_acknowledged=False)
    return {**updated, "impact_summary": {"affected_count": impact["affected_count"]}}


@router.post("/dictionaries/{dictionary_id}/duplicate", status_code=201)
def duplicate_dictionary(
    request: Request,
    dictionary_id: str,
    body: DictionaryDuplicateRequest | None = None,
) -> dict[str, Any]:
    dup = studio_ctx(request).repo.duplicate_dictionary(
        dictionary_id, new_name=body.name if body else None
    )
    if not dup:
        raise HTTPException(status_code=404, detail=bi("辞書が見つかりません。", "Dictionary not found."))
    return dup


@router.delete("/dictionaries/{dictionary_id}")
def delete_dictionary(request: Request, dictionary_id: str) -> dict[str, Any]:
    try:
        deleted = studio_ctx(request).repo.delete_dictionary(dictionary_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail=bi("辞書が見つかりません。", "Dictionary not found."))
    return {"deleted": True}


@router.get("/dictionaries/{dictionary_id}/export")
def export_dictionary(request: Request, dictionary_id: str) -> dict[str, Any]:
    exported = studio_ctx(request).repo.export_dictionary(dictionary_id)
    if not exported:
        raise HTTPException(status_code=404, detail=bi("辞書が見つかりません。", "Dictionary not found."))
    return exported


@router.get("/dictionaries/{dictionary_id}/entries")
def list_dictionary_entries(request: Request, dictionary_id: str) -> list[dict[str, Any]]:
    return studio_ctx(request).repo.list_dictionary_entries(dictionary_id)


@router.post("/dictionaries/{dictionary_id}/export-tabular")
def export_dictionary_tabular_route(
    request: Request, dictionary_id: str, body: DictionaryExportTabularRequest
) -> dict[str, Any]:
    st = studio_ctx(request)
    try:
        content, dict_name, count = export_dictionary_to_tabular(
            st.repo,
            dictionary_id,
            format_type=body.format_type,
            category=body.category,
            entry_ids=body.entry_ids,
            escape_csv_formulas=body.escape_csv_formulas,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    ext = ".tsv" if body.format_type == "tsv" else ".csv"
    ts = datetime.now().astimezone().strftime("%y%m%d_%H%M%S")
    default_name = (
        body.suggested_filename
        or f"{sanitize_filename_segment(dict_name, fallback='dictionary', max_length=60)}_{ts}{ext}"
    )
    safe_name = sanitize_filename_segment(default_name, fallback=f"dictionary{ext}", max_length=160)
    if not safe_name.lower().endswith(ext):
        safe_name = f"{safe_name}{ext}"

    if body.use_native_dialog:
        default_dir = (st.paths.exports_dir / "dictionaries").resolve()
        default_dir.mkdir(parents=True, exist_ok=True)
        try:
            res = call_open_native_picker(
                kind="save_csv",
                title=bi("読み上げ辞書を保存", "Save Reading Dictionary"),
                initial_dir=str(default_dir),
                initial_file=safe_name,
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        picked_paths: list[str] = list(res.get("paths") or [])
        if res.get("cancelled") or not picked_paths:
            return {"cancelled": True, "saved_path": None, "entry_count": count}
        dest = Path(picked_paths[0]).expanduser().resolve()
        write_bytes_atomic(dest, content.encode("utf-8"))
        st.recent_export_paths.add(dest)
        return {
            "cancelled": False,
            "saved_path": str(dest),
            "filename": dest.name,
            "entry_count": count,
        }

    return {
        "cancelled": False,
        "filename": safe_name,
        "content": content,
        "entry_count": count,
        "format_type": body.format_type,
    }


@router.post("/dictionaries/{dictionary_id}/entries", status_code=201)
def create_dictionary_entry(
    request: Request, dictionary_id: str, body: DictionaryEntryCreate
) -> dict[str, Any]:
    repo = studio_ctx(request).repo
    entry = repo.create_dictionary_entry(dictionary_id, body.model_dump())
    impact = scan_dictionary_impact(repo, sync_flags=True, include_acknowledged=False)
    return {**entry, "impact_summary": {"affected_count": impact["affected_count"]}}


@router.post("/dictionaries/{dictionary_id}/entries/bulk")
def bulk_update_dictionary_entries(
    request: Request, dictionary_id: str, body: DictionaryEntryBulkRequest
) -> dict[str, Any]:
    repo = studio_ctx(request).repo
    try:
        res = repo.bulk_update_dictionary_entries(
            dictionary_id,
            body.entry_ids,
            action=body.action,
            category=body.category,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    impact = scan_dictionary_impact(repo, sync_flags=True, include_acknowledged=False)
    return {**res, "impact_summary": {"affected_count": impact["affected_count"]}}


@router.post("/dictionary-entries/{entry_id}/duplicate", status_code=201)
def duplicate_dictionary_entry(request: Request, entry_id: str) -> dict[str, Any]:
    dup = studio_ctx(request).repo.duplicate_dictionary_entry(entry_id)
    if not dup:
        raise HTTPException(status_code=404, detail=bi("辞書項目が見つかりません。", "Dictionary entry not found."))
    return dup


@router.patch("/dictionary-entries/{entry_id}")
def update_dictionary_entry(
    request: Request, entry_id: str, body: DictionaryEntryUpdate
) -> dict[str, Any]:
    repo = studio_ctx(request).repo
    patch = body.model_dump(exclude_unset=True)
    for field_name, label in (
        ("surface", bi("表記", "Surface text")),
        ("reading", bi("読み上げ用表記", "Reading text")),
    ):
        if field_name in patch:
            val = str(patch[field_name] or "").strip()
            if not val:
                raise HTTPException(
                    status_code=400,
                    detail=bi(f"{label}を入力してください。", f"Please enter {label}."),
                )
            patch[field_name] = val
    updated = repo.update_dictionary_entry(entry_id, patch)
    if not updated:
        raise HTTPException(status_code=404, detail=bi("辞書項目が見つかりません。", "Dictionary entry not found."))
    impact = scan_dictionary_impact(repo, sync_flags=True, include_acknowledged=False)
    return {**updated, "impact_summary": {"affected_count": impact["affected_count"]}}


@router.delete("/dictionary-entries/{entry_id}")
def delete_dictionary_entry(request: Request, entry_id: str) -> dict[str, Any]:
    repo = studio_ctx(request).repo
    if not repo.delete_dictionary_entry(entry_id):
        raise HTTPException(status_code=404, detail=bi("辞書項目が見つかりません。", "Dictionary entry not found."))
    impact = scan_dictionary_impact(repo, sync_flags=True, include_acknowledged=False)
    return {"deleted": True, "impact_summary": {"affected_count": impact["affected_count"]}}


@router.get("/projects/{project_id}/dictionaries")
def list_project_dictionaries(request: Request, project_id: str) -> list[dict[str, Any]]:
    repo = studio_ctx(request).repo
    ensure_project_exists(repo, project_id)
    return repo.list_dictionary_assignments("project", project_id)


@router.put("/projects/{project_id}/dictionaries")
def update_project_dictionaries(
    request: Request, project_id: str, body: DictionaryAssignmentsUpdate
) -> list[dict[str, Any]]:
    repo = studio_ctx(request).repo
    ensure_project_exists(repo, project_id)
    updated = repo.set_dictionary_assignments(
        "project", project_id, [a.model_dump() for a in body.assignments]
    )
    scan_dictionary_impact(repo, project_id=project_id, sync_flags=True, include_acknowledged=False)
    return updated


@router.get("/presets/{preset_id}/dictionaries")
def list_preset_dictionaries(request: Request, preset_id: str) -> list[dict[str, Any]]:
    repo = studio_ctx(request).repo
    if not repo.get_preset(preset_id):
        raise HTTPException(status_code=404, detail=bi("プリセットが見つかりません。", "Preset not found."))
    return repo.list_dictionary_assignments("preset", preset_id)


@router.put("/presets/{preset_id}/dictionaries")
def update_preset_dictionaries(
    request: Request, preset_id: str, body: DictionaryAssignmentsUpdate
) -> list[dict[str, Any]]:
    repo = studio_ctx(request).repo
    if not repo.get_preset(preset_id):
        raise HTTPException(status_code=404, detail=bi("プリセットが見つかりません。", "Preset not found."))
    updated = repo.set_dictionary_assignments(
        "preset", preset_id, [a.model_dump() for a in body.assignments]
    )
    scan_dictionary_impact(repo, sync_flags=True, include_acknowledged=False)
    return updated


@router.get("/projects/{project_id}/dictionary-impact")
def get_project_dictionary_impact(
    request: Request, project_id: str, include_acknowledged: bool = Query(default=True)
) -> dict[str, Any]:
    repo = studio_ctx(request).repo
    ensure_project_exists(repo, project_id)
    return scan_dictionary_impact(
        repo,
        project_id=project_id,
        sync_flags=True,
        include_acknowledged=include_acknowledged,
    )
