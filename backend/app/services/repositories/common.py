"""Shared helpers used by 2+ repository modules (reorder normalization, unique naming, default preset lookup, scope validation)."""
from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from typing import Any

VALID_DICTIONARY_SCOPES = frozenset({"global", "domain", "character", "project"})


def validate_dictionary_scope(scope: str) -> str:
    if scope not in VALID_DICTIONARY_SCOPES:
        raise ValueError(f"不正な辞書スコープです: {scope}")
    return scope


def normalize_reorder_ids(existing_ids: list[str], requested_ids: Iterable[str]) -> list[str]:
    """Order requested valid IDs first (deduplicated) and append any remaining existing IDs."""
    existing_set = set(existing_ids)
    ordered: list[str] = []
    seen: set[str] = set()
    for item_id in requested_ids:
        if item_id in existing_set and item_id not in seen:
            ordered.append(item_id)
            seen.add(item_id)
    for item_id in existing_ids:
        if item_id not in seen:
            ordered.append(item_id)
            seen.add(item_id)
    return ordered


def make_unique_import_name(base_name: str, existing_names: set[str]) -> str:
    """Return base_name if unused, else append ' (インポート)' / ' (インポート N)'."""
    if base_name not in existing_names:
        return base_name
    candidate = f"{base_name} (インポート)"
    suffix = 2
    while candidate in existing_names:
        candidate = f"{base_name} (インポート {suffix})"
        suffix += 1
    return candidate


def fetch_default_preset_id(conn: sqlite3.Connection, character_id: str) -> str | None:
    row = conn.execute(
        "SELECT id FROM character_presets WHERE character_id = ? AND archived = 0 ORDER BY is_default DESC, created_at ASC LIMIT 1",
        (character_id,),
    ).fetchone()
    return row["id"] if row else None


def serialize_character_export_meta(char: dict[str, Any]) -> dict[str, Any]:
    return {
        "slug": char["slug"],
        "name": char["name"],
        "description": char["description"],
        "tags": list(char["tags"]),
        "notes": char["notes"],
    }
