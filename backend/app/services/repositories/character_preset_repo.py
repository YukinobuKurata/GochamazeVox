"""Repository mixin for Characters, CharacterPresets, local asset bootstrap, and portable preset JSON."""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any

from app.core.config import (
    SYSTEM_UNASSIGNED_NAME,
    SYSTEM_UNASSIGNED_SLUG,
    AppPaths,
    load_local_defaults,
)
from app.core.i18n import bi
from app.db.database import Database, dumps_json, new_id, utc_now_iso
from app.services.repositories.common import (
    fetch_default_preset_id,
    make_unique_import_name,
    normalize_reorder_ids,
    serialize_character_export_meta,
)
from app.services.repositories.mappers import coerce_bool, row_to_character, row_to_preset

_VALID_SLUG_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


class CharacterPresetRepositoryMixin:
    db: Database
    paths: AppPaths

    def ensure_system_unassigned_character(self) -> dict[str, Any]:
        """Ensure the built-in preset-free system character exists and return it."""
        with self.db.readonly() as conn:
            row = conn.execute(
                "SELECT id FROM characters WHERE slug = ?",
                (SYSTEM_UNASSIGNED_SLUG,),
            ).fetchone()
        if row:
            char = self.get_character(row["id"])
            if char:
                return char
        now = utc_now_iso()
        cid = new_id()
        with self.db.transaction() as conn:
            existing = conn.execute(
                "SELECT id FROM characters WHERE slug = ?",
                (SYSTEM_UNASSIGNED_SLUG,),
            ).fetchone()
            if existing:
                cid = existing["id"]
                conn.execute(
                    "UPDATE characters SET is_system = 1, archived = 0, updated_at = ? WHERE id = ?",
                    (now, cid),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO characters (
                        id, slug, name, thumbnail_path, description, tags_json, notes,
                        sort_order, archived, is_system, created_at, updated_at
                    ) VALUES (?, ?, ?, NULL, ?, '[]', '', 999999, 0, 1, ?, ?)
                    """,
                    (
                        cid,
                        SYSTEM_UNASSIGNED_SLUG,
                        SYSTEM_UNASSIGNED_NAME,
                        "Built-in system slot for preset-free / unassigned TTS synthesis.",
                        now,
                        now,
                    ),
                )
        return self.get_character(cid)  # type: ignore[return-value]

    def list_characters(
        self, include_archived: bool = False, include_system: bool = False
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        if not include_archived:
            clauses.append("archived = 0")
        if not include_system:
            clauses.append("is_system = 0")
        sql = "SELECT * FROM characters"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY is_system ASC, sort_order ASC, name ASC"
        with self.db.readonly() as conn:
            chars = [row_to_character(r) for r in conn.execute(sql).fetchall()]
            presets = [
                row_to_preset(r)
                for r in conn.execute(
                    "SELECT * FROM character_presets WHERE archived = 0 ORDER BY is_default DESC, name ASC"
                ).fetchall()
            ]
        by_char: dict[str, list[dict[str, Any]]] = {}
        for p in presets:
            by_char.setdefault(p["character_id"], []).append(p)
        for c in chars:
            c["presets"] = by_char.get(c["id"], [])
        return chars

    def get_character(self, character_id: str) -> dict[str, Any] | None:
        with self.db.readonly() as conn:
            row = conn.execute("SELECT * FROM characters WHERE id = ?", (character_id,)).fetchone()
            if not row:
                return None
            c = row_to_character(row)
            c["presets"] = [
                row_to_preset(r)
                for r in conn.execute(
                    "SELECT * FROM character_presets WHERE character_id = ? AND archived = 0 ORDER BY is_default DESC, name ASC",
                    (character_id,),
                ).fetchall()
            ]
            return c

    def create_character(self, data: dict[str, Any]) -> dict[str, Any]:
        cid = new_id()
        now = utc_now_iso()
        slug = data["slug"].strip()
        if slug == SYSTEM_UNASSIGNED_SLUG:
            raise ValueError(
                bi(
                    f"キャラクター ID「{SYSTEM_UNASSIGNED_SLUG}」はシステム予約済みのため使用できません。",
                    f'Character ID "{SYSTEM_UNASSIGNED_SLUG}" is reserved for the system.',
                )
            )
        if not _VALID_SLUG_RE.match(slug):
            raise ValueError(
                bi(
                    "キャラクター ID は半角英数字・ハイフン・アンダースコアのみ（1〜64文字）で入力してください。",
                    "Character ID must be 1-64 characters using ASCII letters, digits, hyphens, or underscores.",
                )
            )
        name = data["name"].strip()
        if not name:
            raise ValueError(bi("キャラクター名を入力してください。", "Character name is required."))
        try:
            with self.db.transaction() as conn:
                row_max = conn.execute(
                    "SELECT COALESCE(MAX(sort_order), 0) AS m FROM characters WHERE is_system = 0"
                ).fetchone()
                next_order = int(row_max["m"]) + 10
                conn.execute(
                    """
                    INSERT INTO characters (id, slug, name, thumbnail_path, description, tags_json, notes, sort_order, archived, is_system, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)
                    """,
                    (
                        cid,
                        slug,
                        name,
                        data.get("thumbnail_path"),
                        data.get("description", ""),
                        dumps_json(data.get("tags", [])),
                        data.get("notes", ""),
                        next_order,
                        now,
                        now,
                    ),
                )
                if data.get("create_default_preset", True):
                    settings = self.get_app_settings()  # type: ignore[attr-defined]
                    conn.execute(
                        """
                        INSERT INTO character_presets (
                            id, character_id, name, is_default, base_model, model_precision,
                            speaker_mode, base_caption, duration_mode, default_speed, seed_mode,
                            created_at, updated_at
                        ) VALUES (?, ?, ?, 1, ?, ?, 'no_ref', '', 'auto', 1.0, 'random', ?, ?)
                        """,
                        (
                            new_id(),
                            cid,
                            "標準プリセット",
                            settings.get("default_base_model", "Aratako/Irodori-TTS-v4.1-Small"),
                            settings.get("default_model_precision", "fp32"),
                            now,
                            now,
                        ),
                    )
        except sqlite3.IntegrityError as exc:
            raise ValueError(
                bi(
                    f"キャラクター ID「{slug}」はすでに使用されています。",
                    f'Character ID "{slug}" is already in use.',
                )
            ) from exc
        return self.get_character(cid)  # type: ignore[return-value]

    def update_character(self, character_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        existing = self.get_character(character_id)
        if not existing:
            return None
        if existing.get("is_system"):
            forbidden = {"slug", "name", "archived"} & set(patch.keys())
            if forbidden:
                raise ValueError(
                    bi(
                        "組み込みの「キャラクター指定なし」枠は ID・名前・アーカイブ状態を変更できません。",
                        'The built-in "No Character" slot cannot change its ID, name, or archive state.',
                    )
                )
        merged = {**existing, **patch}
        new_slug = str(merged["slug"]).strip()
        new_name = str(merged["name"]).strip()
        if not existing.get("is_system"):
            if new_slug == SYSTEM_UNASSIGNED_SLUG:
                raise ValueError(
                    bi(
                        f"キャラクター ID「{SYSTEM_UNASSIGNED_SLUG}」はシステム予約済みのため使用できません。",
                        f'Character ID "{SYSTEM_UNASSIGNED_SLUG}" is reserved for the system.',
                    )
                )
            if not _VALID_SLUG_RE.match(new_slug):
                raise ValueError(
                    bi(
                        "キャラクター ID は半角英数字・ハイフン・アンダースコアのみ（1〜64文字）で入力してください。",
                        "Character ID must be 1-64 characters using ASCII letters, digits, hyphens, or underscores.",
                    )
                )
            if not new_name:
                raise ValueError(
                    bi("キャラクター名を入力してください。", "Character name is required.")
                )
        now = utc_now_iso()
        try:
            with self.db.transaction() as conn:
                conn.execute(
                    """
                    UPDATE characters
                    SET slug = ?, name = ?, thumbnail_path = ?, description = ?,
                        tags_json = ?, notes = ?, archived = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        new_slug,
                        new_name,
                        merged["thumbnail_path"],
                        merged["description"],
                        dumps_json(merged["tags"]),
                        merged["notes"],
                        1 if merged["archived"] else 0,
                        now,
                        character_id,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError(
                bi(
                    f"キャラクター ID「{new_slug}」はすでに使用されています。",
                    f'Character ID "{new_slug}" is already in use.',
                )
            ) from exc
        return self.get_character(character_id)

    def reorder_characters(self, character_ids: list[str]) -> list[dict[str, Any]]:
        now = utc_now_iso()
        with self.db.transaction() as conn:
            rows = conn.execute(
                "SELECT id FROM characters WHERE is_system = 0 ORDER BY sort_order ASC, name ASC"
            ).fetchall()
            ordered = normalize_reorder_ids([r["id"] for r in rows], character_ids)
            for idx, cid in enumerate(ordered, start=1):
                conn.execute(
                    "UPDATE characters SET sort_order = ?, updated_at = ? WHERE id = ?",
                    (idx * 10, now, cid),
                )
        return self.list_characters(include_system=False)

    def get_preset(self, preset_id: str) -> dict[str, Any] | None:
        with self.db.readonly() as conn:
            row = conn.execute("SELECT * FROM character_presets WHERE id = ?", (preset_id,)).fetchone()
        return row_to_preset(row) if row else None

    def get_default_preset_for_character(self, character_id: str) -> dict[str, Any] | None:
        with self.db.readonly() as conn:
            pid = fetch_default_preset_id(conn, character_id)
            if not pid:
                return None
            row = conn.execute("SELECT * FROM character_presets WHERE id = ?", (pid,)).fetchone()
        return row_to_preset(row) if row else None

    def create_preset(self, character_id: str, data: dict[str, Any]) -> dict[str, Any]:
        pid = new_id()
        now = utc_now_iso()
        is_default = bool(data.get("is_default", False))
        with self.db.transaction() as conn:
            if is_default:
                conn.execute(
                    "UPDATE character_presets SET is_default = 0 WHERE character_id = ?",
                    (character_id,),
                )
            conn.execute(
                """
                INSERT INTO character_presets (
                    id, character_id, name, is_default, base_model, model_precision,
                    speaker_mode, ref_audio_paths_json, ref_latent_paths_json,
                    speaker_inversion_path, lora_adapter_path, lora_enabled, base_caption,
                    duration_mode, default_speed, target_seconds, seed_mode, fixed_seed,
                    inference_params_json, dictionary_ids_json, notes, archived, version,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 1, ?, ?)
                """,
                (
                    pid,
                    character_id,
                    data["name"].strip(),
                    1 if is_default else 0,
                    data.get("base_model", "Aratako/Irodori-TTS-v4.1-Small"),
                    data.get("model_precision", "fp32"),
                    data.get("speaker_mode", "no_ref"),
                    dumps_json(data.get("ref_audio_paths", [])),
                    dumps_json(data.get("ref_latent_paths", [])),
                    data.get("speaker_inversion_path") or None,
                    data.get("lora_adapter_path") or None,
                    1 if coerce_bool(data.get("lora_enabled"), True) else 0,
                    data.get("base_caption", ""),
                    data.get("duration_mode", "auto"),
                    float(data.get("default_speed", 1.0)),
                    data.get("target_seconds"),
                    data.get("seed_mode", "random"),
                    data.get("fixed_seed"),
                    dumps_json(data.get("inference_params", {})),
                    dumps_json(data.get("dictionary_ids", [])),
                    data.get("notes", ""),
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM character_presets WHERE id = ?", (pid,)).fetchone()
        return row_to_preset(row)

    def update_preset(self, preset_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        existing = self.get_preset(preset_id)
        if not existing:
            return None
        merged = {**existing, **patch}
        now = utc_now_iso()
        with self.db.transaction() as conn:
            if merged.get("is_default"):
                conn.execute(
                    "UPDATE character_presets SET is_default = 0 WHERE character_id = ? AND id != ?",
                    (existing["character_id"], preset_id),
                )
            conn.execute(
                """
                UPDATE character_presets
                SET name = ?, is_default = ?, base_model = ?, model_precision = ?,
                    speaker_mode = ?, ref_audio_paths_json = ?, ref_latent_paths_json = ?,
                    speaker_inversion_path = ?, lora_adapter_path = ?, lora_enabled = ?,
                    base_caption = ?,
                    duration_mode = ?, default_speed = ?, target_seconds = ?,
                    seed_mode = ?, fixed_seed = ?, inference_params_json = ?,
                    dictionary_ids_json = ?, notes = ?, archived = ?,
                    version = version + 1, updated_at = ?
                WHERE id = ?
                """,
                (
                    merged["name"].strip(),
                    1 if merged["is_default"] else 0,
                    merged["base_model"],
                    merged["model_precision"],
                    merged["speaker_mode"],
                    dumps_json(merged["ref_audio_paths"]),
                    dumps_json(merged["ref_latent_paths"]),
                    merged["speaker_inversion_path"] or None,
                    merged["lora_adapter_path"] or None,
                    1 if coerce_bool(merged.get("lora_enabled"), True) else 0,
                    merged["base_caption"],
                    merged["duration_mode"],
                    float(merged["default_speed"]),
                    merged["target_seconds"],
                    merged["seed_mode"],
                    merged["fixed_seed"],
                    dumps_json(merged["inference_params"]),
                    dumps_json(merged["dictionary_ids"]),
                    merged["notes"],
                    1 if merged["archived"] else 0,
                    now,
                    preset_id,
                ),
            )
            row = conn.execute("SELECT * FROM character_presets WHERE id = ?", (preset_id,)).fetchone()
        if "dictionary_ids" in patch and isinstance(merged.get("dictionary_ids"), list):
            self.set_dictionary_assignments(  # type: ignore[attr-defined]
                "preset",
                preset_id,
                [
                    {"dictionary_id": str(did), "priority": (i + 1) * 10, "enabled": True}
                    for i, did in enumerate(merged["dictionary_ids"])
                ],
            )
        return row_to_preset(row)

    def duplicate_preset(self, preset_id: str, new_name: str | None = None) -> dict[str, Any] | None:
        existing = self.get_preset(preset_id)
        if not existing:
            return None
        copy_data = dict(existing)
        copy_data["name"] = new_name or f"{existing['name']} (コピー)"
        copy_data["is_default"] = False
        return self.create_preset(existing["character_id"], copy_data)

    def delete_preset(self, preset_id: str) -> bool:
        existing = self.get_preset(preset_id)
        if not existing:
            return False
        char_id = existing["character_id"]
        now = utc_now_iso()
        with self.db.transaction() as conn:
            fallback = conn.execute(
                """
                SELECT id FROM character_presets
                WHERE character_id = ? AND id != ? AND archived = 0
                ORDER BY is_default DESC, created_at ASC
                LIMIT 1
                """,
                (char_id, preset_id),
            ).fetchone()
            fallback_id = fallback["id"] if fallback else None
            conn.execute(
                "UPDATE dialogue_characters SET preset_id = ?, updated_at = ? WHERE preset_id = ?",
                (fallback_id, now, preset_id),
            )
            if existing["is_default"] and fallback_id is not None:
                conn.execute(
                    "UPDATE character_presets SET is_default = 1, updated_at = ? WHERE id = ?",
                    (now, fallback_id),
                )
            cur = conn.execute("DELETE FROM character_presets WHERE id = ?", (preset_id,))
            return cur.rowcount > 0

    def _serialize_preset_for_export(self, preset: dict[str, Any]) -> dict[str, Any]:
        return {
            "name": preset["name"],
            "is_default": bool(preset["is_default"]),
            "base_model": preset["base_model"],
            "model_precision": preset["model_precision"],
            "speaker_mode": preset["speaker_mode"],
            "ref_audio_paths": list(preset.get("ref_audio_paths") or []),
            "ref_latent_paths": list(preset.get("ref_latent_paths") or []),
            "speaker_inversion_path": preset.get("speaker_inversion_path"),
            "lora_adapter_path": preset.get("lora_adapter_path"),
            "lora_enabled": coerce_bool(preset.get("lora_enabled"), True),
            "base_caption": preset.get("base_caption", ""),
            "duration_mode": preset.get("duration_mode", "auto"),
            "default_speed": float(preset.get("default_speed", 1.0)),
            "target_seconds": preset.get("target_seconds"),
            "seed_mode": preset.get("seed_mode", "random"),
            "fixed_seed": preset.get("fixed_seed"),
            "inference_params": dict(preset.get("inference_params") or {}),
            "notes": preset.get("notes", ""),
        }

    def export_preset(self, preset_id: str) -> dict[str, Any] | None:
        preset = self.get_preset(preset_id)
        if not preset:
            return None
        char = self.get_character(preset["character_id"])
        if not char:
            return None
        return {
            "export_type": "irodori_presets",
            "schema_version": 1,
            "exported_at": utc_now_iso(),
            "character": serialize_character_export_meta(char),
            "presets": [self._serialize_preset_for_export(preset)],
        }

    def export_character_presets(self, character_id: str) -> dict[str, Any] | None:
        char = self.get_character(character_id)
        if not char:
            return None
        return {
            "export_type": "irodori_presets",
            "schema_version": 1,
            "exported_at": utc_now_iso(),
            "character": serialize_character_export_meta(char),
            "presets": [self._serialize_preset_for_export(p) for p in char["presets"]],
        }

    def import_character_presets(self, character_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        char = self.get_character(character_id)
        if not char:
            raise KeyError("キャラクターが見つかりません。")
        if not isinstance(payload, dict):
            raise ValueError("プリセットJSONの形式が不正です。")

        raw_presets: list[dict[str, Any]]
        if payload.get("export_type") == "irodori_presets":
            if int(payload.get("schema_version", 0)) != 1:
                raise ValueError(
                    f"未対応のプリセットエクスポート形式です: schema_version={payload.get('schema_version')}"
                )
            presets_val = payload.get("presets")
            if not isinstance(presets_val, list) or len(presets_val) == 0:
                raise ValueError("インポート可能なプリセットが JSON 内に含まれていません。")
            raw_presets = [p for p in presets_val if isinstance(p, dict)]
        elif "name" in payload and ("base_model" in payload or "speaker_mode" in payload):
            raw_presets = [payload]
        else:
            raise ValueError("Irodori プリセット用の JSON ファイルではありません。")

        if not raw_presets:
            raise ValueError("有効なプリセットデータが見つかりませんでした。")

        existing_names = {p["name"] for p in char["presets"]}
        has_existing_default = any(p["is_default"] for p in char["presets"])
        any_imported_default = any(bool(p.get("is_default")) for p in raw_presets)

        imported: list[dict[str, Any]] = []
        for idx, item in enumerate(raw_presets):
            base_name = (
                str(item.get("name") or f"インポートプリセット {idx + 1}").strip()
                or f"インポートプリセット {idx + 1}"
            )
            unique_name = make_unique_import_name(base_name, existing_names)
            existing_names.add(unique_name)

            should_be_default = False
            if not has_existing_default:
                should_be_default = bool(item.get("is_default")) if any_imported_default else idx == 0
                if should_be_default:
                    has_existing_default = True

            created = self.create_preset(
                character_id,
                {
                    "name": unique_name,
                    "is_default": should_be_default,
                    "base_model": str(item.get("base_model") or "Aratako/Irodori-TTS-v4.1-Small"),
                    "model_precision": str(item.get("model_precision") or "fp32"),
                    "speaker_mode": str(item.get("speaker_mode") or "no_ref"),
                    "ref_audio_paths": list(item.get("ref_audio_paths") or []),
                    "ref_latent_paths": list(item.get("ref_latent_paths") or []),
                    "speaker_inversion_path": item.get("speaker_inversion_path") or None,
                    "lora_adapter_path": item.get("lora_adapter_path") or None,
                    "lora_enabled": coerce_bool(item.get("lora_enabled"), True),
                    "base_caption": str(item.get("base_caption") or ""),
                    "duration_mode": str(item.get("duration_mode") or "auto"),
                    "default_speed": float(item.get("default_speed") or 1.0),
                    "target_seconds": item.get("target_seconds"),
                    "seed_mode": str(item.get("seed_mode") or "random"),
                    "fixed_seed": item.get("fixed_seed"),
                    "inference_params": dict(item.get("inference_params") or {}),
                    "notes": str(item.get("notes") or ""),
                },
            )
            imported.append(created)
        return {"imported": imported, "count": len(imported)}

    def bootstrap_local_characters(self) -> dict[str, Any]:
        local = load_local_defaults(self.paths)
        known = local.get("known_character_assets") or {}
        created: list[str] = []
        skipped: list[str] = []
        base_model = local.get("default_base_model", "Aratako/Irodori-TTS-v4.1-Small")
        for slug, info in known.items():
            with self.db.readonly() as conn:
                existing = conn.execute("SELECT id FROM characters WHERE slug = ?", (slug,)).fetchone()
            if existing:
                skipped.append(slug)
                continue
            thumb = info.get("thumbnail")
            char = self.create_character(
                {
                    "slug": slug,
                    "name": info.get("display_name", slug),
                    "thumbnail_path": thumb if thumb and Path(thumb).is_file() else None,
                    "description": "ローカル既存資産から初期登録",
                    "create_default_preset": False,
                }
            )
            si = info.get("speaker_inversion")
            lora = info.get("lora_adapter")
            ref_wav = info.get("ref_wav")
            if si and Path(si).is_file():
                self.create_preset(
                    char["id"],
                    {
                        "name": "v4.1 Small（Speaker Inversion + LoRA）",
                        "is_default": True,
                        "base_model": base_model,
                        "model_precision": "fp32",
                        "speaker_mode": "ref_embed",
                        "speaker_inversion_path": si,
                        "lora_adapter_path": lora if lora and Path(lora).is_dir() else None,
                        "ref_audio_paths": [ref_wav] if ref_wav and Path(ref_wav).is_file() else [],
                    },
                )
            if ref_wav and Path(ref_wav).is_file():
                self.create_preset(
                    char["id"],
                    {
                        "name": "v4.1 Small（参照音声）",
                        "is_default": not (si and Path(si).is_file()),
                        "base_model": base_model,
                        "model_precision": "fp32",
                        "speaker_mode": "ref_wav",
                        "ref_audio_paths": [ref_wav],
                        "speaker_inversion_path": si if si and Path(si).is_file() else None,
                        "lora_adapter_path": lora if lora and Path(lora).is_dir() else None,
                    },
                )
            created.append(slug)
        return {"created": created, "skipped": skipped}
