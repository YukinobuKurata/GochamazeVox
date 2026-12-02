"""Application / DB commit layer for tabular script imports."""
from __future__ import annotations

import re
from typing import Any

from app.services.repository import StudioRepository
from app.services.staleness_service import scan_staleness
from app.services.tabular.catalog import DIALOGUE_METADATA_STR_KEYS
from app.services.tabular.codec import resolve_input_rows
from app.services.tabular.diff import plan_tabular_import


def ensure_new_character(
    repo: StudioRepository,
    slug: str,
    name: str,
    created_cache: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    norm_key = slug.strip().lower()
    if norm_key in created_cache:
        return created_cache[norm_key]

    existing_chars = repo.list_characters(include_archived=True)
    existing_slugs = {c["slug"].lower(): c for c in existing_chars}
    if norm_key in existing_slugs:
        created_cache[norm_key] = existing_slugs[norm_key]
        return existing_slugs[norm_key]

    safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", slug.strip()).strip("_") or "char"
    candidate = safe_slug
    suffix = 2
    while candidate.lower() in existing_slugs:
        candidate = f"{safe_slug}_{suffix}"
        suffix += 1

    created = repo.create_character(
        {
            "slug": candidate,
            "name": (name or candidate).strip(),
            "description": "台本インポート時に自動作成",
        }
    )
    created_cache[norm_key] = created
    created_cache[candidate.lower()] = created
    return created


def resolve_preset_id_for_character(
    repo: StudioRepository, character_id: str, preset_ref: str | None
) -> str | None:
    if not preset_ref:
        return None
    char = repo.get_character(character_id)
    if not char:
        return None
    ref_norm = preset_ref.strip().lower()
    for p in char.get("presets") or []:
        if p["id"].lower() == ref_norm or p["name"].strip().lower() == ref_norm:
            return p["id"]
    return None


def commit_tabular_import(
    repo: StudioRepository,
    project_id: str,
    *,
    raw_text: str | None = None,
    file_content_base64: str | None = None,
    rows: list[list[Any]] | None = None,
    encoding: str = "auto",
    delimiter: str = "auto",
    format_type: str = "auto",
    header_row_index: int | None = 0,
    column_mappings: list[dict[str, Any]] | None = None,
    preset_id: str | None = None,
    duplicate_policy: str = "skip_existing",
    unknown_character_actions: dict[str, dict[str, Any]] | None = None,
    default_character_ids: list[str] | None = None,
    zero_pad_numeric_ids: bool = True,
    source_meta: dict[str, Any] | None = None,
    match_import_source_id: str | None = None,
    source_match_mode: str = "prefer_same_source",
) -> dict[str, Any]:
    """Execute a verified tabular import into the project.

    NEVER enqueues TTS generation jobs (per requirement 9.4).
    """
    matrix, detected_encoding, detected_delimiter = resolve_input_rows(
        raw_text=raw_text,
        file_content_base64=file_content_base64,
        rows=rows,
        encoding=encoding,
        delimiter=delimiter,
    )
    plan = plan_tabular_import(
        repo,
        project_id,
        matrix=matrix,
        format_type=format_type,
        header_row_index=header_row_index,
        column_mappings=column_mappings,
        preset_id=preset_id,
        duplicate_policy=duplicate_policy,
        unknown_character_actions=unknown_character_actions,
        default_character_ids=default_character_ids,
        zero_pad_numeric_ids=zero_pad_numeric_ids,
        source_meta=source_meta,
        match_import_source_id=match_import_source_id,
        source_match_mode=source_match_mode,
    )
    if plan["errors"]:
        first_msg = plan["errors"][0]["message"]
        raise ValueError(f"インポート前検証エラーが {len(plan['errors'])} 件あります: {first_msg}")

    planned_dialogues: list[dict[str, Any]] = plan["_planned_dialogues"]

    import_source_id: str | None = None
    if source_meta and source_meta.get("source_type") and source_meta.get("source_identifier"):
        recorded = repo.record_import_source(project_id, source_meta)
        import_source_id = recorded["id"]
    elif match_import_source_id:
        import_source_id = match_import_source_id

    created_chars_cache: dict[str, dict[str, Any]] = {}
    created_character_slugs: list[str] = []
    created_dialogues = 0
    updated_dialogues = 0
    skipped_dialogues = 0
    upserted_assignments = 0
    updated_dialogue_ids: list[str] = []

    for item in planned_dialogues:
        action = item["action"]
        if action == "skip":
            skipped_dialogues += 1
            continue

        dlg_data = dict(item["dialogue"])
        if import_source_id:
            dlg_data["import_source_id"] = import_source_id

        if action == "create":
            dlg_data["character_ids"] = []
            created_dlg = repo.create_dialogue(project_id, dlg_data)
            dialogue_id = created_dlg["id"]
            created_dialogues += 1
        else:
            dialogue_id = item["existing_dialogue_id"]
            updated_dialogue_ids.append(dialogue_id)
            existing_dlg = repo.get_dialogue(dialogue_id)
            assert existing_dlg is not None
            merged_extra = {
                **(existing_dlg.get("extra_metadata") or {}),
                **(dlg_data.get("extra_metadata") or {}),
            }
            patch: dict[str, Any] = {
                "text": dlg_data["text"],
                "extra_metadata": merged_extra,
            }
            for k in DIALOGUE_METADATA_STR_KEYS:
                if dlg_data.get(k):
                    patch[k] = dlg_data[k]
            for k in ("tts_text", "common_caption", "common_speed", "sort_order", "import_source_id"):
                if dlg_data.get(k) is not None:
                    patch[k] = dlg_data[k]
            if dlg_data.get("tags"):
                patch["tags"] = dlg_data["tags"]
            repo.update_dialogue(dialogue_id, patch)
            updated_dialogues += 1

        existing_dlg_full = repo.get_dialogue(dialogue_id)
        existing_dc_by_char = {
            a["character_id"]: a for a in (existing_dlg_full or {}).get("assignments", [])
        }

        for a in item["assignments"]:
            if a["resolution"] == "create_new":
                ch = ensure_new_character(
                    repo, a["character_slug"], a["character_name"], created_chars_cache
                )
                if ch["slug"] not in created_character_slugs:
                    created_character_slugs.append(ch["slug"])
                char_id = ch["id"]
            else:
                char_id = a["character_id"]

            fields = dict(a["fields"])
            preset_ref = fields.pop("preset_id", None)
            resolved_preset_id = resolve_preset_id_for_character(repo, char_id, preset_ref)
            if resolved_preset_id:
                fields["preset_id"] = resolved_preset_id

            existing_dc = existing_dc_by_char.get(char_id)
            if existing_dc is None:
                dc = repo.assign_character_to_dialogue(dialogue_id, char_id, fields)
                extra_dc_patch = {
                    k: fields[k]
                    for k in ("post_speed", "output_filename")
                    if k in fields and fields[k] is not None
                }
                if extra_dc_patch:
                    repo.update_dialogue_character(dc["id"], extra_dc_patch)
            else:
                if fields:
                    repo.update_dialogue_character(existing_dc["id"], fields)
            upserted_assignments += 1

    staleness_summary: dict[str, Any] | None = None
    if updated_dialogue_ids:
        scan_res = scan_staleness(
            repo,
            project_id=project_id,
            dialogue_ids=updated_dialogue_ids,
            sync_flags=True,
            include_acknowledged=False,
        )
        staleness_summary = {
            "scanned_count": scan_res["scanned_count"],
            "stale_count": scan_res["stale_count"],
            "regen_recommended_count": scan_res["regen_recommended_count"],
            "reprocess_recommended_count": scan_res["reprocess_recommended_count"],
            "counts_by_flag": scan_res["counts_by_flag"],
        }

    return {
        "project_id": project_id,
        "format_type": plan["format_type"],
        "detected_encoding": detected_encoding,
        "detected_delimiter": detected_delimiter,
        "import_source_id": import_source_id,
        "created_dialogues": created_dialogues,
        "updated_dialogues": updated_dialogues,
        "skipped_dialogues": skipped_dialogues,
        "upserted_assignments": upserted_assignments,
        "created_characters": created_character_slugs,
        "diff_counts": plan["summary"]["diff_counts"],
        "missing_in_source_count": len(plan["missing_in_source"]),
        "staleness_summary": staleness_summary,
        "warnings": plan["warnings"],
        "auto_generation_started": False,
    }
