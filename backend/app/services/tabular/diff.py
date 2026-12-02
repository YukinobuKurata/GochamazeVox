"""Diff calculation and import planning layer (read-only against StudioRepository)."""
from __future__ import annotations

from typing import Any

from app.services.repository import StudioRepository
from app.services.tabular.catalog import (
    BUILTIN_IMPORT_MAPPINGS,
    CHARACTER_FIELD_LABELS,
    DIALOGUE_FIELD_LABELS,
    DIALOGUE_METADATA_STR_KEYS,
    LONG_ASSIGNMENT_FIELD_LABELS,
)
from app.services.tabular.codec import MAX_PREVIEW_ROWS, canonical_external_id, resolve_input_rows
from app.services.tabular.parser import (
    detect_format_and_mapping,
    normalize_column_mappings,
    parse_import_rows,
)


def float_changed(old_val: Any, new_val: Any, tol: float = 1e-4) -> bool:
    if new_val is None:
        return False
    if old_val is None:
        return True
    try:
        return abs(float(old_val) - float(new_val)) > tol
    except (TypeError, ValueError):
        return str(old_val) != str(new_val)


def compute_reimport_diff(
    existing: dict[str, Any],
    incoming_dlg: dict[str, Any],
    incoming_assignments: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute granular per-dialogue and per-character re-import diffs (Requirement 22.3)."""
    diff_flags: list[str] = []
    dialogue_changed_fields: list[str] = []
    metadata_changed_fields: list[str] = []
    changed_characters: list[dict[str, Any]] = []
    added_characters: list[str] = []

    if str(incoming_dlg.get("text") or "") != str(existing.get("text") or ""):
        dialogue_changed_fields.append("text")
    inc_tts = incoming_dlg.get("tts_text")
    if inc_tts is not None and str(inc_tts) != str(existing.get("tts_text") or ""):
        dialogue_changed_fields.append("tts_text")
    if dialogue_changed_fields:
        diff_flags.append("text_changed")

    common_setting_changed = False
    if incoming_dlg.get("common_caption") is not None and str(
        incoming_dlg.get("common_caption") or ""
    ) != str(existing.get("common_caption") or ""):
        dialogue_changed_fields.append("common_caption")
        common_setting_changed = True
    if float_changed(existing.get("common_speed"), incoming_dlg.get("common_speed")):
        dialogue_changed_fields.append("common_speed")
        common_setting_changed = True

    existing_by_char: dict[str, dict[str, Any]] = {
        a["character_id"]: a for a in (existing.get("assignments") or [])
    }
    for inc_a in incoming_assignments:
        cid = inc_a.get("character_id")
        cname = str(inc_a.get("character_name") or inc_a.get("character_slug") or "")
        cslug = str(inc_a.get("character_slug") or "")
        fields = inc_a.get("fields") or {}
        if not cid or cid not in existing_by_char:
            added_characters.append(cname or cslug)
            continue
        ex_a = existing_by_char[cid]
        c_changed: list[str] = []
        for s_key in ("caption", "tts_text", "emotion", "acting_instruction", "output_filename"):
            if s_key in fields and str(fields[s_key] or "") != str(ex_a.get(s_key) or ""):
                c_changed.append(s_key)
        for f_key in ("speed", "post_speed", "target_seconds"):
            if f_key in fields and float_changed(ex_a.get(f_key), fields[f_key]):
                c_changed.append(f_key)
        if "seed" in fields and fields["seed"] != ex_a.get("seed"):
            c_changed.append("seed")
        if "enabled" in fields and bool(fields["enabled"]) != bool(ex_a.get("enabled", True)):
            c_changed.append("enabled")
        if c_changed:
            changed_characters.append(
                {
                    "character_id": cid,
                    "character_slug": cslug,
                    "character_name": cname,
                    "changed_fields": c_changed,
                }
            )

    if common_setting_changed or changed_characters:
        diff_flags.append("settings_changed")
    if added_characters:
        diff_flags.append("character_added")

    for k in DIALOGUE_METADATA_STR_KEYS:
        val = incoming_dlg.get(k)
        if val and str(val) != str(existing.get(k) or ""):
            metadata_changed_fields.append(k)
    if incoming_dlg.get("tags") and list(incoming_dlg["tags"]) != list(existing.get("tags") or []):
        metadata_changed_fields.append("tags")
    inc_extra = incoming_dlg.get("extra_metadata") or {}
    ex_extra = existing.get("extra_metadata") or {}
    for ek, ev in inc_extra.items():
        if str(ex_extra.get(ek, "")) != str(ev):
            metadata_changed_fields.append(f"extra:{ek}")

    if metadata_changed_fields and not diff_flags:
        diff_flags.append("metadata_only")

    if not diff_flags:
        primary_status = "unchanged"
    elif "text_changed" in diff_flags:
        primary_status = "text_changed"
    elif "settings_changed" in diff_flags:
        primary_status = "settings_changed"
    elif "character_added" in diff_flags:
        primary_status = "character_added"
    else:
        primary_status = "metadata_only"

    return {
        "diff_status": primary_status,
        "diff_flags": diff_flags,
        "dialogue_changed_fields": dialogue_changed_fields,
        "metadata_changed_fields": metadata_changed_fields,
        "changed_characters": changed_characters,
        "added_characters": added_characters,
    }


def find_matching_import_source_id(
    sources: list[dict[str, Any]],
    source_meta: dict[str, Any] | None,
    explicit_source_id: str | None,
) -> tuple[str | None, dict[str, Any] | None]:
    by_id = {s["id"]: s for s in sources}
    if explicit_source_id and explicit_source_id in by_id:
        return explicit_source_id, by_id[explicit_source_id]
    if not source_meta:
        return None, None
    s_type = str(source_meta.get("source_type") or "")
    s_ident = str(source_meta.get("source_identifier") or "")
    s_sheet = source_meta.get("sheet_name") or ""
    s_gid = source_meta.get("sheet_gid")
    if not s_type or not s_ident:
        return None, None
    for s in sources:
        if s["source_type"] == s_type and s["source_identifier"] == s_ident:
            if s_type == "google_sheets":
                if (
                    (s_gid is not None and s.get("sheet_gid") == s_gid)
                    or (s_sheet and (s.get("sheet_name") or "") == s_sheet)
                    or (not s_sheet and s_gid is None)
                ):
                    return s["id"], s
            else:
                return s["id"], s
    return None, None


def plan_tabular_import(
    repo: StudioRepository,
    project_id: str,
    *,
    matrix: list[list[str]],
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
    max_preview_rows: int = MAX_PREVIEW_ROWS,
) -> dict[str, Any]:
    """Build a complete deterministic import plan + validation report without mutating DB."""
    project = repo.get_project(project_id)
    if not project:
        raise KeyError("プロジェクトが見つかりません。")

    characters = repo.list_characters(include_archived=False)
    unknown_actions = unknown_character_actions or {}

    preset_mapping: dict[str, Any] | None = None
    if preset_id and not column_mappings:
        builtin = next((p for p in BUILTIN_IMPORT_MAPPINGS if p["id"] == preset_id), None)
        if builtin:
            preset_mapping = {**builtin["mapping"], "format_type": builtin["format_type"]}
            if format_type == "auto":
                format_type = builtin["format_type"]
        else:
            db_preset = repo.get_import_mapping(preset_id)
            if db_preset:
                preset_mapping = {**db_preset["mapping"], "format_type": db_preset["format_type"]}
                if format_type == "auto":
                    format_type = db_preset["format_type"]

    resolved_fmt, auto_mappings, headers = detect_format_and_mapping(
        matrix,
        characters,
        format_type=format_type,
        header_row_index=header_row_index,
        preset_mapping=preset_mapping,
    )
    active_mappings = normalize_column_mappings(column_mappings, auto_mappings, headers)

    existing_dialogues = repo.list_project_dialogues(project_id)
    import_sources = repo.list_project_import_sources(project_id)
    import_sources_by_id = {s["id"]: s for s in import_sources}
    matched_source_id, matched_source_rec = find_matching_import_source_id(
        import_sources, source_meta, match_import_source_id
    )

    existing_by_ext_all: dict[str, list[dict[str, Any]]] = {}
    for d in existing_dialogues:
        canon_ext = canonical_external_id(str(d.get("external_id") or ""))
        if canon_ext:
            existing_by_ext_all.setdefault(canon_ext, []).append(d)

    data_start = (header_row_index + 1) if header_row_index is not None else 0
    parsed = parse_import_rows(
        matrix=matrix,
        resolved_fmt=resolved_fmt,
        data_start=data_start,
        active_mappings=active_mappings,
        characters=characters,
        unknown_actions=unknown_actions,
        default_character_ids=default_character_ids,
        zero_pad_numeric_ids=zero_pad_numeric_ids,
    )
    planned_dialogues: list[dict[str, Any]] = parsed["planned_dialogues"]
    skipped_empty_rows: int = parsed["skipped_empty_rows"]
    errors: list[dict[str, Any]] = parsed["errors"]
    warnings: list[dict[str, Any]] = parsed["warnings"]
    unknown_chars_counter: dict[str, dict[str, Any]] = parsed["unknown_chars_counter"]

    create_count = 0
    update_count = 0
    skip_count = 0
    assignment_count = 0
    duplicate_external_ids: list[str] = []
    source_mismatch_ids: list[str] = []
    matched_existing_dialogue_ids: set[str] = set()
    diff_counts: dict[str, int] = {
        "added": 0,
        "text_changed": 0,
        "settings_changed": 0,
        "character_added": 0,
        "metadata_only": 0,
        "unchanged": 0,
        "missing_in_source": 0,
    }

    has_incoming_source_ident = bool(
        matched_source_id or (source_meta and source_meta.get("source_identifier"))
    )

    seen_in_import_canon: dict[str, str] = {}
    for item in planned_dialogues:
        ext_id = item["dialogue"]["external_id"]
        canon_ext = canonical_external_id(ext_id)
        if canon_ext and resolved_fmt == "wide":
            if canon_ext in seen_in_import_canon:
                warnings.append(
                    {
                        "row_number": item["row_numbers"][0] if item["row_numbers"] else None,
                        "severity": "warning",
                        "code": "duplicate_id_in_import",
                        "message": f"行 {item['row_numbers'][0]}: 取り込みデータ内で同一 ID（'{seen_in_import_canon[canon_ext]}' / '{ext_id}'）が重複しています。",
                    }
                )
            else:
                seen_in_import_canon[canon_ext] = ext_id

        candidates = existing_by_ext_all.get(canon_ext, []) if canon_ext else []
        existing: dict[str, Any] | None = None
        source_mismatch = False
        if candidates:
            same_src = (
                next((c for c in candidates if c.get("import_source_id") == matched_source_id), None)
                if matched_source_id
                else None
            )
            if same_src is not None:
                existing = same_src
            else:
                first_cand = candidates[0]
                cand_src_id = first_cand.get("import_source_id")
                is_diff_src = bool(
                    cand_src_id and has_incoming_source_ident and cand_src_id != matched_source_id
                )
                if source_match_mode == "strict_source" and is_diff_src:
                    existing = None
                    source_mismatch = True
                    source_mismatch_ids.append(ext_id)
                else:
                    existing = first_cand
                    if is_diff_src:
                        source_mismatch = True
                        source_mismatch_ids.append(ext_id)

        item["source_mismatch"] = source_mismatch
        if existing is not None:
            matched_existing_dialogue_ids.add(existing["id"])
            duplicate_external_ids.append(ext_id)
            diff_info = compute_reimport_diff(existing, item["dialogue"], item["assignments"])
            item["diff"] = diff_info
            diff_counts[diff_info["diff_status"]] = diff_counts.get(diff_info["diff_status"], 0) + 1
            if duplicate_policy == "skip_existing":
                item["action"] = "skip"
                item["existing_dialogue_id"] = existing["id"]
                skip_count += 1
            elif duplicate_policy == "update_existing":
                item["action"] = "update"
                item["existing_dialogue_id"] = existing["id"]
                update_count += 1
                assignment_count += len(item["assignments"])
            else:
                item["action"] = "create"
                item["existing_dialogue_id"] = None
                create_count += 1
                assignment_count += len(item["assignments"])
        else:
            item["diff"] = {
                "diff_status": "added",
                "diff_flags": ["added"],
                "dialogue_changed_fields": [],
                "metadata_changed_fields": [],
                "changed_characters": [],
                "added_characters": [
                    str(a.get("character_name") or a.get("character_slug") or "")
                    for a in item["assignments"]
                ],
            }
            diff_counts["added"] += 1
            item["action"] = "create"
            item["existing_dialogue_id"] = None
            create_count += 1
            assignment_count += len(item["assignments"])

    missing_in_source: list[dict[str, Any]] = []
    if existing_dialogues and (matched_source_id or duplicate_external_ids):
        for d in existing_dialogues:
            if d["id"] in matched_existing_dialogue_ids:
                continue
            if matched_source_id and d.get("import_source_id") != matched_source_id:
                continue
            if not matched_source_id and d.get("import_source_id") is not None and has_incoming_source_ident:
                continue
            missing_in_source.append(
                {
                    "dialogue_id": d["id"],
                    "external_id": d.get("external_id", ""),
                    "order_index": d.get("order_index", 0),
                    "category": d.get("category", ""),
                    "text": d.get("text", ""),
                    "has_takes": any((a.get("take_count") or 0) > 0 for a in (d.get("assignments") or [])),
                }
            )
    diff_counts["missing_in_source"] = len(missing_in_source)

    if source_mismatch_ids:
        if source_match_mode == "strict_source":
            warnings.append(
                {
                    "row_number": None,
                    "severity": "warning",
                    "code": "different_import_source",
                    "message": (
                        f"別のインポート元（別ファイル/別シート）と同じ ID が {len(source_mismatch_ids)} 件見つかりました。"
                        "厳格モードのため既存を上書きせず新規行として扱います（改訂シートを再インポートする場合は「対応するインポート元」を指定してください）。"
                    ),
                }
            )
        else:
            warnings.append(
                {
                    "row_number": None,
                    "severity": "warning",
                    "code": "different_import_source",
                    "message": (
                        f"別のインポート元に由来する既存セリフと同一 ID が {len(source_mismatch_ids)} 件一致しました。"
                        "異なるファイル・シートの誤上書きを防ぐため、意図した再インポートか確認してください。"
                    ),
                }
            )

    if missing_in_source:
        warnings.append(
            {
                "row_number": None,
                "severity": "info",
                "code": "missing_in_source",
                "message": (
                    f"今回の取り込みデータに含まれていない既存セリフが {len(missing_in_source)} 件あります（既存セリフ・音声は自動削除されず保持されます）。"
                ),
            }
        )

    if duplicate_external_ids:
        policy_label = {
            "skip_existing": "スキップ",
            "update_existing": "既存を更新（Take保持）",
            "append_new": "新規追加",
        }.get(duplicate_policy, duplicate_policy)
        warnings.append(
            {
                "row_number": None,
                "severity": "info",
                "code": "duplicate_external_ids",
                "message": f"既存プロジェクトと重複する ID が {len(duplicate_external_ids)} 件あります（方針: {policy_label}）。",
            }
        )

    preview_rows: list[dict[str, Any]] = []
    for item in planned_dialogues[:max_preview_rows]:
        d = item["dialogue"]
        diff_info = item.get("diff") or {}
        preview_rows.append(
            {
                "row_numbers": item["row_numbers"],
                "action": item["action"],
                "diff_status": diff_info.get("diff_status", "added"),
                "diff_flags": diff_info.get("diff_flags", []),
                "dialogue_changed_fields": diff_info.get("dialogue_changed_fields", []),
                "metadata_changed_fields": diff_info.get("metadata_changed_fields", []),
                "changed_characters": diff_info.get("changed_characters", []),
                "added_characters": diff_info.get("added_characters", []),
                "source_mismatch": bool(item.get("source_mismatch", False)),
                "external_id": d["external_id"],
                "category": d["category"],
                "text": d["text"],
                "original_speaker": d["original_speaker"],
                "extra_metadata_keys": list(d["extra_metadata"].keys()),
                "assignments": [
                    {
                        "character_slug": a["character_slug"],
                        "character_name": a["character_name"],
                        "resolution": a["resolution"],
                        "caption": a["fields"].get("caption"),
                        "speed": a["fields"].get("speed"),
                    }
                    for a in item["assignments"]
                ],
            }
        )

    sample_raw_rows = matrix[data_start : data_start + 5]

    return {
        "format_type": resolved_fmt,
        "header_row_index": header_row_index,
        "headers": headers,
        "column_mappings": active_mappings,
        "total_input_rows": max(0, len(matrix) - data_start),
        "skipped_empty_rows": skipped_empty_rows,
        "matched_import_source": (
            {
                "id": matched_source_rec["id"],
                "source_type": matched_source_rec["source_type"],
                "source_identifier": matched_source_rec["source_identifier"],
                "sheet_name": matched_source_rec.get("sheet_name"),
            }
            if matched_source_rec
            else None
        ),
        "source_match_mode": source_match_mode,
        "summary": {
            "total_dialogues": len(planned_dialogues),
            "create_count": create_count,
            "update_count": update_count,
            "skip_count": skip_count,
            "assignment_count": assignment_count,
            "error_count": len(errors),
            "warning_count": len(warnings),
            "unknown_character_count": len(unknown_chars_counter),
            "diff_counts": diff_counts,
        },
        "unknown_characters": list(unknown_chars_counter.values()),
        "duplicate_external_ids": duplicate_external_ids,
        "source_mismatch_ids": source_mismatch_ids,
        "missing_in_source": missing_in_source,
        "errors": errors,
        "warnings": warnings,
        "sample_raw_rows": sample_raw_rows,
        "preview_rows": preview_rows,
        "total_preview_rows": len(planned_dialogues),
        "preview_truncated": len(planned_dialogues) > max_preview_rows,
        "can_commit": len(errors) == 0 and (create_count + update_count) > 0,
        "_planned_dialogues": planned_dialogues,
        "_matched_source_id": matched_source_id,
        "_import_sources_by_id": import_sources_by_id,
    }


def preview_tabular_import(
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
    max_preview_rows: int = MAX_PREVIEW_ROWS,
) -> dict[str, Any]:
    """Validate and preview a tabular import without writing to SQLite."""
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
        max_preview_rows=max_preview_rows,
    )
    plan.pop("_planned_dialogues", None)
    plan.pop("_matched_source_id", None)
    plan.pop("_import_sources_by_id", None)
    plan["detected_encoding"] = detected_encoding
    plan["detected_delimiter"] = detected_delimiter
    plan["available_targets"] = {
        "dialogue_fields": DIALOGUE_FIELD_LABELS,
        "long_fields": LONG_ASSIGNMENT_FIELD_LABELS,
        "character_fields": CHARACTER_FIELD_LABELS,
    }
    return plan
