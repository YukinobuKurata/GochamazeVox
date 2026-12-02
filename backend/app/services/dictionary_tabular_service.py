"""Unified tabular import/export for User Dictionaries (CSV / TSV / Google Sheets).

Reuses the proven encoding/delimiter/CSV/TSV parser from `tabular_import_service.py`
and read-only Google Sheets rows from `google_sheets_service.py`.
"""
from __future__ import annotations

from typing import Any

from app.services.dictionary_impact_service import scan_dictionary_impact
from app.services.repository import StudioRepository
from app.services.tabular.codec import (
    normalize_header,
    parse_bool,
    resolve_input_rows,
    write_csv_rows,
)

DICT_FIELD_LABELS: dict[str, str] = {
    "surface": "表記（変換対象）[必須]",
    "reading": "読み上げ用表記 [必須]",
    "category": "カテゴリー",
    "tags": "タグ（カンマ/セミコロン区切り）",
    "priority": "優先度（数値・小さいほど優先）",
    "match_type": "一致方式 (exact / word_boundary / case_insensitive)",
    "enabled": "有効 (true / false)",
    "notes": "メモ・補足",
    "source": "出典・根拠資料",
    "source_url": "参考URL",
}

DICT_HEADER_ALIASES: dict[str, str] = {
    "surface": "surface",
    "word": "surface",
    "term": "surface",
    "表記": "surface",
    "単語": "surface",
    "変換対象": "surface",
    "語句": "surface",
    "reading": "reading",
    "yomi": "reading",
    "pronunciation": "reading",
    "読み": "reading",
    "読み方": "reading",
    "読み上げ用表記": "reading",
    "読み上げ表記": "reading",
    "フリガナ": "reading",
    "ふりがな": "reading",
    "category": "category",
    "カテゴリー": "category",
    "カテゴリ": "category",
    "分野": "category",
    "tags": "tags",
    "tag": "tags",
    "タグ": "tags",
    "priority": "priority",
    "優先度": "priority",
    "match_type": "match_type",
    "一致方式": "match_type",
    "一致": "match_type",
    "enabled": "enabled",
    "有効": "enabled",
    "状態": "enabled",
    "notes": "notes",
    "note": "notes",
    "memo": "notes",
    "メモ": "notes",
    "備考": "notes",
    "補足": "notes",
    "source": "source",
    "出典": "source",
    "根拠": "source",
    "source_url": "source_url",
    "url": "source_url",
    "参考url": "source_url",
}

EXPORT_DICT_COLUMNS: tuple[str, ...] = (
    "surface",
    "reading",
    "category",
    "tags",
    "priority",
    "match_type",
    "enabled",
    "notes",
    "source",
    "source_url",
)


def _auto_detect_dict_mappings(headers: list[str]) -> list[dict[str, Any]]:
    mappings: list[dict[str, Any]] = []
    used_targets: set[str] = set()
    for idx, h in enumerate(headers):
        norm = normalize_header(h)
        target = DICT_HEADER_ALIASES.get(norm)
        if target and target not in used_targets:
            used_targets.add(target)
            mappings.append({"column_index": idx, "header": h, "target": target})
        else:
            mappings.append({"column_index": idx, "header": h, "target": "ignore"})

    # Positional fallback when headerless or unrecognized (col 0 = surface, col 1 = reading)
    if "surface" not in used_targets and len(headers) >= 1:
        mappings[0]["target"] = "surface"
    if "reading" not in used_targets and len(headers) >= 2:
        mappings[1]["target"] = "reading"
    return mappings


def _parse_bool_cell(val: str, default: bool = True) -> bool:
    parsed = parse_bool(val)
    return default if parsed is None else parsed


def _parse_match_type(val: str) -> str:
    s = str(val or "").strip().lower()
    if s in {"word_boundary", "word", "英単語境界"}:
        return "word_boundary"
    if s in {"case_insensitive", "ci", "大小文字無視"}:
        return "case_insensitive"
    return "exact"


def preview_dictionary_tabular_import(
    repo: StudioRepository,
    *,
    raw_text: str | None = None,
    file_content_base64: str | None = None,
    rows: list[list[Any]] | None = None,
    encoding: str = "auto",
    delimiter: str = "auto",
    header_row_index: int | None = 0,
    column_mappings: list[dict[str, Any]] | None = None,
    target_dictionary_id: str | None = None,
    mode: str = "merge_skip",
) -> dict[str, Any]:
    matrix, detected_encoding, detected_delim = resolve_input_rows(
        raw_text=raw_text,
        file_content_base64=file_content_base64,
        rows=rows,
        encoding=encoding,
        delimiter=delimiter,
    )
    if not matrix:
        raise ValueError("インポート対象のデータが空です。")

    col_count = len(matrix[0])
    if header_row_index is not None and 0 <= header_row_index < len(matrix):
        headers = [str(c).strip() for c in matrix[header_row_index]]
        data_rows = matrix[header_row_index + 1 :]
        start_row_num = header_row_index + 2
    else:
        headers = [f"列{i + 1}" for i in range(col_count)]
        data_rows = matrix
        start_row_num = 1

    mappings = (
        [
            {
                "column_index": int(m["column_index"]),
                "header": headers[int(m["column_index"])]
                if 0 <= int(m["column_index"]) < len(headers)
                else str(m.get("header") or ""),
                "target": str(m.get("target") or "ignore"),
            }
            for m in column_mappings
        ]
        if column_mappings
        else _auto_detect_dict_mappings(headers)
    )

    col_to_target = {
        int(m["column_index"]): str(m["target"])
        for m in mappings
        if str(m.get("target")) in DICT_FIELD_LABELS
    }

    existing_keys: dict[tuple[str, str], dict[str, Any]] = {}
    if target_dictionary_id and mode != "create_new":
        for e in repo.list_dictionary_entries(target_dictionary_id):
            existing_keys[(e["surface"], e["match_type"])] = e

    preview_items: list[dict[str, Any]] = []
    seen_in_file: set[tuple[str, str]] = set()
    new_count = 0
    update_count = 0
    skip_count = 0
    error_count = 0

    for offset, row in enumerate(data_rows):
        row_num = start_row_num + offset
        if all(not str(c).strip() for c in row):
            continue
        rec: dict[str, str] = {}
        for col_idx, field in col_to_target.items():
            if col_idx < len(row):
                rec[field] = str(row[col_idx]).strip()

        surface = rec.get("surface", "").strip()
        reading = rec.get("reading", "").strip()
        category = rec.get("category", "").strip()
        tags_raw = rec.get("tags", "")
        tags = [t.strip() for t in tags_raw.replace(";", ",").split(",") if t.strip()]
        prio_raw = rec.get("priority", "")
        try:
            priority = int(prio_raw) if prio_raw else 100
        except ValueError:
            priority = 100
        match_type = _parse_match_type(rec.get("match_type", ""))
        enabled = _parse_bool_cell(rec.get("enabled", ""), default=True)
        notes = rec.get("notes", "").strip()
        source = rec.get("source", "").strip()
        source_url = rec.get("source_url", "").strip()

        errors: list[str] = []
        if not surface:
            errors.append("表記（surface）が空です")
        if not reading:
            errors.append("読み上げ用表記（reading）が空です")

        key = (surface, match_type)
        existing_match = existing_keys.get(key)
        in_file_dup = key in seen_in_file

        if errors:
            action = "error"
            error_count += 1
        elif in_file_dup:
            action = "skip" if mode != "merge_overwrite" else "update"
            if action == "skip":
                skip_count += 1
            else:
                update_count += 1
        elif existing_match is not None:
            if mode == "merge_overwrite":
                action = "update"
                update_count += 1
            else:
                action = "skip"
                skip_count += 1
        else:
            action = "create"
            new_count += 1

        if not errors:
            seen_in_file.add(key)

        preview_items.append(
            {
                "row_number": row_num,
                "action": action,
                "surface": surface,
                "reading": reading,
                "existing_reading": existing_match["reading"] if existing_match else None,
                "category": category,
                "tags": tags,
                "priority": priority,
                "match_type": match_type,
                "enabled": enabled,
                "notes": notes,
                "source": source,
                "source_url": source_url,
                "errors": errors,
            }
        )

    return {
        "detected_encoding": detected_encoding,
        "detected_delimiter": "tsv" if detected_delim == "\t" else "csv",
        "headers": headers,
        "column_mappings": mappings,
        "field_labels": DICT_FIELD_LABELS,
        "total_rows": len(preview_items),
        "new_count": new_count,
        "update_count": update_count,
        "skip_count": skip_count,
        "error_count": error_count,
        "items": preview_items,
    }


def commit_dictionary_tabular_import(
    repo: StudioRepository,
    *,
    raw_text: str | None = None,
    file_content_base64: str | None = None,
    rows: list[list[Any]] | None = None,
    encoding: str = "auto",
    delimiter: str = "auto",
    header_row_index: int | None = 0,
    column_mappings: list[dict[str, Any]] | None = None,
    target_dictionary_id: str | None = None,
    new_dictionary_name: str | None = None,
    new_dictionary_scope: str = "domain",
    mode: str = "merge_skip",
) -> dict[str, Any]:
    if mode not in {"merge_skip", "merge_overwrite", "create_new"}:
        raise ValueError(f"不正な取り込み方式です: {mode}")

    dest_dict_id = target_dictionary_id
    if mode == "create_new" or not dest_dict_id:
        created = repo.create_dictionary(
            {
                "name": (new_dictionary_name or "").strip() or "インポート辞書",
                "scope": new_dictionary_scope if new_dictionary_scope in {"global", "domain", "character", "project"} else "domain",
            }
        )
        dest_dict_id = created["id"]
    elif not repo.get_dictionary(dest_dict_id):
        raise KeyError("取り込み先の辞書が見つかりません。")

    preview = preview_dictionary_tabular_import(
        repo,
        raw_text=raw_text,
        file_content_base64=file_content_base64,
        rows=rows,
        encoding=encoding,
        delimiter=delimiter,
        header_row_index=header_row_index,
        column_mappings=column_mappings,
        target_dictionary_id=dest_dict_id,
        mode=mode,
    )

    existing_map = {
        (e["surface"], e["match_type"]): e for e in repo.list_dictionary_entries(dest_dict_id)
    }

    added = 0
    updated = 0
    skipped = 0
    for item in preview["items"]:
        if item["errors"]:
            skipped += 1
            continue
        key = (item["surface"], item["match_type"])
        existing = existing_map.get(key)
        if existing is not None:
            if mode == "merge_overwrite":
                repo.update_dictionary_entry(
                    existing["id"],
                    {
                        "reading": item["reading"],
                        "category": item["category"],
                        "tags": item["tags"],
                        "priority": item["priority"],
                        "enabled": item["enabled"],
                        "notes": item["notes"],
                        "source": item["source"],
                        "source_url": item["source_url"],
                    },
                )
                updated += 1
            else:
                skipped += 1
        else:
            created_e = repo.create_dictionary_entry(
                dest_dict_id,
                {
                    "surface": item["surface"],
                    "reading": item["reading"],
                    "category": item["category"],
                    "tags": item["tags"],
                    "priority": item["priority"],
                    "match_type": item["match_type"],
                    "enabled": item["enabled"],
                    "notes": item["notes"],
                    "source": item["source"],
                    "source_url": item["source_url"],
                },
            )
            existing_map[key] = created_e
            added += 1

    impact = scan_dictionary_impact(repo, sync_flags=True, include_acknowledged=False)
    return {
        "dictionary_id": dest_dict_id,
        "added_entries": added,
        "updated_entries": updated,
        "skipped_entries": skipped,
        "error_entries": preview["error_count"],
        "impact_summary": {"affected_count": impact["affected_count"]},
    }


def export_dictionary_to_tabular(
    repo: StudioRepository,
    dictionary_id: str,
    *,
    format_type: str = "csv",
    category: str | None = None,
    entry_ids: list[str] | None = None,
    escape_csv_formulas: bool = False,
) -> tuple[str, str, int]:
    """Export dictionary entries as CSV (UTF-8 BOM) or TSV string. Returns (content, dict_name, count)."""
    d = repo.get_dictionary(dictionary_id)
    if not d:
        raise KeyError("辞書が見つかりません。")
    entries = repo.list_dictionary_entries(dictionary_id)
    if category is not None and category.strip() != "":
        cat = category.strip()
        entries = [e for e in entries if (e.get("category") or "").strip() == cat]
    if entry_ids:
        id_set = set(entry_ids)
        entries = [e for e in entries if e["id"] in id_set]

    delim = "\t" if format_type == "tsv" else ","
    rows_out = [
        [
            e["surface"],
            e["reading"],
            e.get("category", ""),
            ",".join(e.get("tags") or []),
            int(e.get("priority", 100)),
            e.get("match_type", "exact"),
            "true" if e.get("enabled", True) else "false",
            e.get("notes", ""),
            e.get("source", ""),
            e.get("source_url", ""),
        ]
        for e in entries
    ]
    content = write_csv_rows(
        EXPORT_DICT_COLUMNS,
        rows_out,
        delimiter=delim,
        escape_csv_formulas=escape_csv_formulas,
    )
    return content, d["name"], len(entries)


def build_dictionary_csv_template() -> str:
    return write_csv_rows(
        EXPORT_DICT_COLUMNS,
        [
            ["役小角", "えんのおづぬ", "歴史・民俗学", "人物", "100", "exact", "true", "修験道の開祖", "", ""],
            ["鏡板", "かがみいた", "能楽", "舞台", "100", "exact", "true", "能舞台の背景の松の絵", "", ""],
            ["LoRA", "ローラ", "AI・IT", "AI", "100", "word_boundary", "true", "Low-Rank Adaptation", "", ""],
        ],
    )
