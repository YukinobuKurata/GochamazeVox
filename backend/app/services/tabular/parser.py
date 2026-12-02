"""Parsing layer: format/column detection, mapping normalization, and Wide/Long row extraction."""
from __future__ import annotations

import re
from typing import Any

from app.services.tabular.catalog import (
    CHARACTER_COLUMN_RE,
    CHARACTER_FIELD_LABELS,
    DIALOGUE_FIELD_LABELS,
    DIALOGUE_HEADER_ALIASES,
    DIALOGUE_METADATA_STR_KEYS,
    LONG_ASSIGNMENT_FIELD_LABELS,
    LONG_HEADER_ALIASES,
)
from app.services.tabular.codec import (
    canonical_external_id,
    format_external_id,
    normalize_header,
    parse_bool,
    parse_float,
    parse_int,
)


def match_dialogue_header(norm: str) -> str | None:
    if norm in DIALOGUE_HEADER_ALIASES:
        return DIALOGUE_HEADER_ALIASES[norm]
    if norm.startswith("引用元") or "引用箇所" in norm:
        return "source"
    if "身体動作" in norm and "日本語訳" in norm:
        return "motion_prompt_ja"
    if "身体動作" in norm:
        return "motion_prompt"
    if "増補改訂" in norm or "longcat" in norm:
        return "extended_motion_prompt"
    if norm.startswith("k列") and "日本語訳" in norm:
        return "extended_motion_prompt_ja"
    if "表記の必要性" in norm:
        return "citation_display_required"
    return None


def match_character_column(raw_header: str, characters: list[dict[str, Any]]) -> tuple[str, str] | None:
    stripped = str(raw_header or "").replace("\u3000", " ").strip()
    m = CHARACTER_COLUMN_RE.match(stripped)
    if m:
        return m.group(1).strip(), m.group(2).strip().lower()

    for ch in characters:
        cname = str(ch.get("name") or "").strip()
        if not cname:
            continue
        for field_name in CHARACTER_FIELD_LABELS:
            prefix = f"{cname}_{field_name}"
            if stripped.lower().startswith(prefix.lower()):
                return str(ch["slug"]), field_name
    return None


def detect_format_and_mapping(
    rows: list[list[str]],
    characters: list[dict[str, Any]],
    *,
    format_type: str = "auto",
    header_row_index: int | None = 0,
    preset_mapping: dict[str, Any] | None = None,
) -> tuple[str, list[dict[str, Any]], list[str]]:
    """Detect wide vs long format and generate default column mappings."""
    col_count = max((len(r) for r in rows), default=0)
    if col_count == 0:
        return ("wide" if format_type == "auto" else format_type), [], []

    if header_row_index is not None and 0 <= header_row_index < len(rows):
        headers = [str(c).strip() for c in rows[header_row_index]]
    else:
        headers = [f"列{idx + 1}" for idx in range(col_count)]

    if preset_mapping and isinstance(preset_mapping.get("column_mappings"), list):
        saved_cols: list[dict[str, Any]] = preset_mapping["column_mappings"]
        by_header = {
            normalize_header(str(c.get("header") or "")): c
            for c in saved_cols
            if str(c.get("header") or "").strip()
        }
        by_idx = {int(c["column_index"]): c for c in saved_cols if "column_index" in c}
        resolved_fmt = (
            format_type
            if format_type in {"wide", "long"}
            else str(preset_mapping.get("format_type") or "wide")
        )
        mapped_cols: list[dict[str, Any]] = []
        for idx in range(col_count):
            hdr = headers[idx] if idx < len(headers) else f"列{idx + 1}"
            norm = normalize_header(hdr)
            src_rule = by_header.get(norm) if (header_row_index is not None and norm) else None
            if src_rule is None:
                src_rule = by_idx.get(idx)
            if src_rule is not None:
                mapped_cols.append(
                    {
                        "column_index": idx,
                        "header": hdr,
                        "target": src_rule.get("target", "extra_metadata"),
                        "character_slug": src_rule.get("character_slug"),
                        "character_field": src_rule.get("character_field"),
                        "extra_key": src_rule.get("extra_key")
                        or (hdr if src_rule.get("target") == "extra_metadata" else None),
                    }
                )
            else:
                mapped_cols.append(
                    {
                        "column_index": idx,
                        "header": hdr,
                        "target": "extra_metadata" if hdr else "ignore",
                        "character_slug": None,
                        "character_field": None,
                        "extra_key": hdr or f"col_{idx + 1}",
                    }
                )
        return resolved_fmt, mapped_cols, headers

    if header_row_index is None:
        positional = (
            preset_mapping.get("positional_defaults", [])
            if isinstance(preset_mapping, dict)
            else []
        )
        pos_by_idx = {int(item["column_index"]): item for item in positional if "column_index" in item}
        resolved_fmt = (
            format_type
            if format_type in {"wide", "long"}
            else str((preset_mapping or {}).get("format_type") or "wide")
        )
        mapped_cols = []
        for idx in range(col_count):
            hdr = headers[idx]
            rule = pos_by_idx.get(idx)
            if rule:
                mapped_cols.append(
                    {
                        "column_index": idx,
                        "header": hdr,
                        "target": rule.get("target", "extra_metadata"),
                        "character_slug": rule.get("character_slug"),
                        "character_field": rule.get("character_field"),
                        "extra_key": rule.get("extra_key"),
                    }
                )
            elif not pos_by_idx and idx == 0:
                mapped_cols.append(
                    {
                        "column_index": idx,
                        "header": hdr,
                        "target": "text",
                        "character_slug": None,
                        "character_field": None,
                        "extra_key": None,
                    }
                )
            else:
                mapped_cols.append(
                    {
                        "column_index": idx,
                        "header": hdr,
                        "target": "extra_metadata",
                        "character_slug": None,
                        "character_field": None,
                        "extra_key": f"col_{idx + 1}",
                    }
                )
        return resolved_fmt, mapped_cols, headers

    has_char_prefixed_cols = False
    has_character_id_col = False
    for hdr in headers:
        norm = normalize_header(hdr)
        if match_character_column(hdr, characters) is not None:
            has_char_prefixed_cols = True
        if LONG_HEADER_ALIASES.get(norm) == "character_id":
            has_character_id_col = True

    if format_type in {"wide", "long"}:
        resolved_fmt = format_type
    elif has_character_id_col and not has_char_prefixed_cols:
        resolved_fmt = "long"
    else:
        resolved_fmt = "wide"

    data_rows = rows[header_row_index + 1 :] if header_row_index is not None else rows
    mapped_cols = []
    for idx in range(col_count):
        hdr = headers[idx] if idx < len(headers) else ""
        norm = normalize_header(hdr)

        if resolved_fmt == "wide":
            char_match = match_character_column(hdr, characters)
            if char_match is not None:
                c_slug, c_field = char_match
                mapped_cols.append(
                    {
                        "column_index": idx,
                        "header": hdr,
                        "target": "character_field",
                        "character_slug": c_slug,
                        "character_field": c_field,
                        "extra_key": None,
                    }
                )
                continue

            dlg_field = match_dialogue_header(norm)
            if dlg_field is not None:
                mapped_cols.append(
                    {
                        "column_index": idx,
                        "header": hdr,
                        "target": dlg_field,
                        "character_slug": None,
                        "character_field": None,
                        "extra_key": None,
                    }
                )
                continue

            if norm in {"caption", "声の生成用のプロンプト", "voice_prompt"}:
                mapped_cols.append(
                    {
                        "column_index": idx,
                        "header": hdr,
                        "target": "common_caption",
                        "character_slug": None,
                        "character_field": None,
                        "extra_key": None,
                    }
                )
                continue
            if norm in {"speed", "話速"}:
                mapped_cols.append(
                    {
                        "column_index": idx,
                        "header": hdr,
                        "target": "common_speed",
                        "character_slug": None,
                        "character_field": None,
                        "extra_key": None,
                    }
                )
                continue
        else:
            long_field = LONG_HEADER_ALIASES.get(norm)
            if long_field is not None:
                mapped_cols.append(
                    {
                        "column_index": idx,
                        "header": hdr,
                        "target": long_field,
                        "character_slug": None,
                        "character_field": None,
                        "extra_key": None,
                    }
                )
                continue
            dlg_field = match_dialogue_header(norm)
            if dlg_field == "tts_text":
                mapped_cols.append(
                    {
                        "column_index": idx,
                        "header": hdr,
                        "target": "char_tts_text",
                        "character_slug": None,
                        "character_field": None,
                        "extra_key": None,
                    }
                )
                continue
            if dlg_field is not None:
                mapped_cols.append(
                    {
                        "column_index": idx,
                        "header": hdr,
                        "target": dlg_field,
                        "character_slug": None,
                        "character_field": None,
                        "extra_key": None,
                    }
                )
                continue

        has_any_val = any(idx < len(r) and str(r[idx]).strip() != "" for r in data_rows)
        if hdr or has_any_val:
            mapped_cols.append(
                {
                    "column_index": idx,
                    "header": hdr or f"列{idx + 1}",
                    "target": "extra_metadata",
                    "character_slug": None,
                    "character_field": None,
                    "extra_key": hdr or f"col_{idx + 1}",
                }
            )
        else:
            mapped_cols.append(
                {
                    "column_index": idx,
                    "header": hdr,
                    "target": "ignore",
                    "character_slug": None,
                    "character_field": None,
                    "extra_key": None,
                }
            )

    return resolved_fmt, mapped_cols, headers


def normalize_column_mappings(
    provided: list[dict[str, Any]] | None,
    auto_mappings: list[dict[str, Any]],
    headers: list[str],
) -> list[dict[str, Any]]:
    if not provided:
        return auto_mappings
    out: list[dict[str, Any]] = []
    for item in provided:
        idx = int(item["column_index"])
        hdr = item.get("header")
        if hdr is None:
            hdr = headers[idx] if 0 <= idx < len(headers) else f"列{idx + 1}"
        target = str(item.get("target") or "ignore").strip()
        extra_key = item.get("extra_key")
        if target == "extra_metadata" and not extra_key:
            extra_key = str(hdr or f"col_{idx + 1}")
        out.append(
            {
                "column_index": idx,
                "header": str(hdr or ""),
                "target": target,
                "character_slug": item.get("character_slug"),
                "character_field": item.get("character_field"),
                "extra_key": extra_key,
            }
        )
    return out


def build_character_lookup(characters: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    lookup: dict[str, dict[str, Any]] = {}
    for ch in characters:
        lookup[str(ch["id"]).lower()] = ch
        lookup[str(ch["slug"]).strip().lower()] = ch
        lookup[str(ch["name"]).strip().lower()] = ch
    return lookup


def resolve_character_ref(
    raw_ref: str,
    char_lookup: dict[str, dict[str, Any]],
    chars_by_id: dict[str, dict[str, Any]],
    unknown_actions: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    key = raw_ref.strip().lower()
    if key in char_lookup:
        return char_lookup[key], None

    action_cfg = unknown_actions.get(raw_ref) or unknown_actions.get(key)
    if isinstance(action_cfg, dict):
        act = str(action_cfg.get("action") or "").strip().lower()
        if act == "map_existing":
            target_id = str(action_cfg.get("character_id") or "").strip()
            if target_id in chars_by_id:
                return chars_by_id[target_id], {"action": "map_existing", "character_id": target_id}
        elif act == "create_new":
            return None, {
                "action": "create_new",
                "slug": str(action_cfg.get("slug") or raw_ref).strip(),
                "name": str(action_cfg.get("name") or raw_ref).strip(),
            }
        elif act == "ignore":
            return None, {"action": "ignore"}
    return None, None


def _extract_dialogue_fields(
    row: list[str],
    row_num: int,
    active_mappings: list[dict[str, Any]],
    zero_pad_numeric_ids: bool,
    errors: list[dict[str, Any]],
) -> dict[str, Any]:
    dlg: dict[str, Any] = {
        "external_id": "",
        "category": "",
        "original_text": "",
        "text": "",
        "tts_text": None,
        "original_speaker": "",
        "scene_id": "",
        "cut_id": "",
        "sort_order": None,
        "common_caption": None,
        "common_speed": None,
        "source": "",
        "source_url": "",
        "citation_display_required": "",
        "reference_notes": "",
        "motion_prompt": "",
        "motion_prompt_ja": "",
        "extended_motion_prompt": "",
        "extended_motion_prompt_ja": "",
        "extra_metadata": {},
        "tags": [],
        "notes": "",
    }
    for m in active_mappings:
        idx = m["column_index"]
        if idx < 0 or idx >= len(row):
            continue
        val = str(row[idx])
        val_stripped = val.strip()
        target = m["target"]
        if target in {"ignore", "character_field"} or target in LONG_ASSIGNMENT_FIELD_LABELS:
            continue
        if target == "extra_metadata":
            extra_key = str(m.get("extra_key") or m.get("header") or f"col_{idx + 1}")
            if val_stripped != "":
                dlg["extra_metadata"][extra_key] = val
        elif target == "common_speed":
            parsed_spd = parse_float(val, "共通話速", row_num, errors)
            if parsed_spd is not None:
                dlg["common_speed"] = parsed_spd
        elif target == "sort_order":
            parsed_ord = parse_int(val, "並び順", row_num, errors)
            if parsed_ord is not None:
                dlg["sort_order"] = parsed_ord
        elif target == "tags":
            if val_stripped:
                dlg["tags"] = [t.strip() for t in re.split(r"[,、;；]", val_stripped) if t.strip()]
        elif target in {"tts_text", "common_caption"}:
            if val_stripped:
                dlg[target] = val_stripped
        elif target == "text":
            dlg["text"] = val.strip()
        elif target == "external_id":
            dlg["external_id"] = format_external_id(
                val_stripped, zero_pad_numeric_ids=zero_pad_numeric_ids
            )
        elif target in DIALOGUE_FIELD_LABELS:
            dlg[target] = val_stripped
    return dlg


def parse_import_rows(
    *,
    matrix: list[list[str]],
    resolved_fmt: str,
    data_start: int,
    active_mappings: list[dict[str, Any]],
    characters: list[dict[str, Any]],
    unknown_actions: dict[str, dict[str, Any]],
    default_character_ids: list[str] | None,
    zero_pad_numeric_ids: bool,
) -> dict[str, Any]:
    """Parse normalized 2D matrix into structured dialogue/assignment records plus validation issues."""
    char_lookup = build_character_lookup(characters)
    chars_by_id = {c["id"]: c for c in characters}
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    unknown_chars_counter: dict[str, dict[str, Any]] = {}

    if not any(m["target"] == "text" for m in active_mappings):
        errors.append(
            {
                "row_number": None,
                "severity": "error",
                "code": "missing_text_column",
                "message": "必須項目「セリフ本文 (text)」に割り当てられた列がありません。",
            }
        )
    if resolved_fmt == "long" and not any(m["target"] == "character_id" for m in active_mappings):
        errors.append(
            {
                "row_number": None,
                "severity": "error",
                "code": "missing_character_column",
                "message": "縦持ち形式では「キャラクターID / 名前 (character_id)」列の割り当てが必要です。",
            }
        )

    def _register_unknown_char(ref: str, row_num: int) -> None:
        key = ref.strip()
        if not key:
            return
        entry = unknown_chars_counter.get(key)
        if entry is None:
            entry = {
                "ref": key,
                "row_count": 0,
                "sample_rows": [],
                "suggested_slug": re.sub(r"[^a-zA-Z0-9_-]+", "_", key).strip("_") or "char",
                "action": (unknown_actions.get(key) or unknown_actions.get(key.lower()) or {}).get(
                    "action", "unresolved"
                ),
            }
            unknown_chars_counter[key] = entry
        entry["row_count"] += 1
        if len(entry["sample_rows"]) < 5 and row_num not in entry["sample_rows"]:
            entry["sample_rows"].append(row_num)

    def _build_assignment(
        raw_ref: str, c_fields: dict[str, Any], row_num: int
    ) -> tuple[dict[str, Any] | None, str | None]:
        existing_char, pending = resolve_character_ref(
            raw_ref, char_lookup, chars_by_id, unknown_actions
        )
        if existing_char is not None:
            return (
                {
                    "character_ref": raw_ref,
                    "character_id": existing_char["id"],
                    "character_slug": existing_char["slug"],
                    "character_name": existing_char["name"],
                    "resolution": "existing",
                    "fields": c_fields,
                },
                f"id:{existing_char['id']}",
            )
        if pending is not None and pending["action"] == "create_new":
            return (
                {
                    "character_ref": raw_ref,
                    "character_id": None,
                    "character_slug": pending["slug"],
                    "character_name": pending["name"],
                    "resolution": "create_new",
                    "fields": c_fields,
                },
                f"new:{pending['slug'].lower()}",
            )
        if pending is not None and pending["action"] == "ignore":
            return None, None
        _register_unknown_char(raw_ref, row_num)
        warnings.append(
            {
                "row_number": row_num,
                "severity": "warning",
                "code": "unknown_character",
                "message": f"行 {row_num}: 未登録キャラクター '{raw_ref}' が見つかりました。対応方法を選択してください。",
            }
        )
        return None, None

    planned_dialogues: list[dict[str, Any]] = []
    skipped_empty_rows = 0

    if resolved_fmt == "wide":
        char_mappings = [m for m in active_mappings if m["target"] == "character_field"]
        for row_idx in range(data_start, len(matrix)):
            row = matrix[row_idx]
            row_num = row_idx + 1
            if all(not str(c).strip() for c in row):
                skipped_empty_rows += 1
                continue

            dlg = _extract_dialogue_fields(row, row_num, active_mappings, zero_pad_numeric_ids, errors)
            if not dlg["text"]:
                errors.append(
                    {
                        "row_number": row_num,
                        "severity": "error",
                        "code": "empty_text",
                        "message": f"行 {row_num}: セリフ本文 (text) が空のため取り込めません。",
                    }
                )
                continue

            per_char_raw: dict[str, dict[str, Any]] = {}
            for m in char_mappings:
                idx = m["column_index"]
                if idx < 0 or idx >= len(row):
                    continue
                val = str(row[idx]).strip()
                if val == "":
                    continue
                c_slug = str(m.get("character_slug") or "").strip()
                c_field = str(m.get("character_field") or "").strip()
                if not c_slug or not c_field:
                    continue
                bucket = per_char_raw.setdefault(c_slug, {})
                if c_field in {"speed", "post_speed", "target_seconds"}:
                    parsed_f = parse_float(val, f"{c_slug}_{c_field}", row_num, errors)
                    if parsed_f is not None:
                        bucket[c_field] = parsed_f
                elif c_field == "seed":
                    parsed_i = parse_int(val, f"{c_slug}_seed", row_num, errors)
                    if parsed_i is not None:
                        bucket["seed"] = parsed_i
                elif c_field == "enabled":
                    parsed_b = parse_bool(val)
                    if parsed_b is not None:
                        bucket["enabled"] = parsed_b
                else:
                    bucket[c_field] = val

            assignments: list[dict[str, Any]] = []
            for raw_slug, c_fields in per_char_raw.items():
                assignment, _ = _build_assignment(raw_slug, c_fields, row_num)
                if assignment is not None:
                    assignments.append(assignment)

            if not assignments and default_character_ids:
                for cid in default_character_ids:
                    ch = chars_by_id.get(cid)
                    if ch:
                        assignments.append(
                            {
                                "character_ref": ch["slug"],
                                "character_id": ch["id"],
                                "character_slug": ch["slug"],
                                "character_name": ch["name"],
                                "resolution": "existing",
                                "fields": {},
                            }
                        )

            planned_dialogues.append(
                {
                    "row_numbers": [row_num],
                    "dialogue": dlg,
                    "assignments": assignments,
                }
            )
    else:
        grouped: dict[str, dict[str, Any]] = {}
        group_order: list[str] = []
        anon_counter = 0

        for row_idx in range(data_start, len(matrix)):
            row = matrix[row_idx]
            row_num = row_idx + 1
            if all(not str(c).strip() for c in row):
                skipped_empty_rows += 1
                continue

            dlg = _extract_dialogue_fields(row, row_num, active_mappings, zero_pad_numeric_ids, errors)
            if not dlg["text"]:
                errors.append(
                    {
                        "row_number": row_num,
                        "severity": "error",
                        "code": "empty_text",
                        "message": f"行 {row_num}: セリフ本文 (text) が空のため取り込めません。",
                    }
                )
                continue

            raw_char_ref = ""
            c_fields = {}
            for m in active_mappings:
                idx = m["column_index"]
                if idx < 0 or idx >= len(row):
                    continue
                val = str(row[idx]).strip()
                target = m["target"]
                if target == "character_id":
                    raw_char_ref = val
                elif target == "char_tts_text" and val:
                    c_fields["tts_text"] = val
                elif target in {"caption", "emotion", "acting_instruction", "preset_id", "output_filename"} and val:
                    c_fields[target] = val
                elif target in {"speed", "post_speed", "target_seconds"} and val:
                    parsed_f = parse_float(val, LONG_ASSIGNMENT_FIELD_LABELS[target], row_num, errors)
                    if parsed_f is not None:
                        c_fields[target] = parsed_f
                elif target == "seed" and val:
                    parsed_i = parse_int(val, "Seed", row_num, errors)
                    if parsed_i is not None:
                        c_fields["seed"] = parsed_i
                elif target == "enabled" and val:
                    parsed_b = parse_bool(val)
                    if parsed_b is not None:
                        c_fields["enabled"] = parsed_b

            if dlg["external_id"]:
                gkey = f"ext:{canonical_external_id(dlg['external_id'])}"
            else:
                anon_counter += 1
                gkey = f"anon:{anon_counter}"

            if gkey not in grouped:
                grouped[gkey] = {
                    "row_numbers": [row_num],
                    "dialogue": dlg,
                    "assignments": [],
                    "_seen_char_keys": {},
                }
                group_order.append(gkey)
            else:
                entry = grouped[gkey]
                entry["row_numbers"].append(row_num)
                if dlg["text"] != entry["dialogue"]["text"]:
                    warnings.append(
                        {
                            "row_number": row_num,
                            "severity": "warning",
                            "code": "long_text_conflict",
                            "message": (
                                f"行 {row_num}: 同一ID '{dlg['external_id']}' でセリフ本文が一致しません"
                                f"（先頭行: '{entry['dialogue']['text'][:24]}' / 行 {row_num}: '{dlg['text'][:24]}'）。先頭行の本文を維持します。"
                            ),
                        }
                    )
                for k in DIALOGUE_METADATA_STR_KEYS:
                    if not entry["dialogue"][k] and dlg[k]:
                        entry["dialogue"][k] = dlg[k]
                entry["dialogue"]["extra_metadata"].update(dlg["extra_metadata"])

            if not raw_char_ref:
                warnings.append(
                    {
                        "row_number": row_num,
                        "severity": "warning",
                        "code": "empty_character_id",
                        "message": f"行 {row_num}: キャラクターIDが空のためキャラ割当をスキップします。",
                    }
                )
                continue

            assignment, dedupe_key = _build_assignment(raw_char_ref, c_fields, row_num)
            if assignment is None or dedupe_key is None:
                continue

            entry = grouped[gkey]
            seen_map: dict[str, int] = entry["_seen_char_keys"]
            if dedupe_key in seen_map:
                warnings.append(
                    {
                        "row_number": row_num,
                        "severity": "warning",
                        "code": "duplicate_character_in_dialogue",
                        "message": (
                            f"行 {row_num}: 同一ID '{dlg['external_id']}' 内でキャラクター '{assignment['character_slug']}' が重複しています。後の行の設定で上書きします。"
                        ),
                    }
                )
                entry["assignments"][seen_map[dedupe_key]] = assignment
            else:
                seen_map[dedupe_key] = len(entry["assignments"])
                entry["assignments"].append(assignment)

        for gkey in group_order:
            item = grouped[gkey]
            planned_dialogues.append(
                {
                    "row_numbers": item["row_numbers"],
                    "dialogue": item["dialogue"],
                    "assignments": item["assignments"],
                }
            )

    return {
        "planned_dialogues": planned_dialogues,
        "skipped_empty_rows": skipped_empty_rows,
        "errors": errors,
        "warnings": warnings,
        "unknown_chars_counter": unknown_chars_counter,
    }
