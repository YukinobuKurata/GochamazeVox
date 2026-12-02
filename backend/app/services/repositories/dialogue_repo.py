"""Repository mixin for Dialogues, M:N DialogueCharacters, Bulk Edit, and Effective Config Resolution."""
from __future__ import annotations

from typing import Any

from app.db.database import Database, dumps_json, loads_json, new_id, utc_now_iso
from app.domain.config_resolver import ResolvedGenerationConfig, resolve_effective_config
from app.services.repositories.common import fetch_default_preset_id, normalize_reorder_ids
from app.services.repositories.mappers import row_to_dc, row_to_dialogue


class DialogueRepositoryMixin:
    db: Database

    def list_project_dialogues(self, project_id: str) -> list[dict[str, Any]]:
        with self.db.readonly() as conn:
            d_rows = conn.execute(
                "SELECT * FROM dialogues WHERE project_id = ? ORDER BY sort_order ASC, created_at ASC",
                (project_id,),
            ).fetchall()
            dialogues = [row_to_dialogue(r) for r in d_rows]
            if not dialogues:
                return []
            d_ids = [d["id"] for d in dialogues]
            placeholders = ",".join("?" for _ in d_ids)
            dc_rows = conn.execute(
                f"""
                SELECT dc.*, c.slug AS character_slug, c.name AS character_name, c.thumbnail_path AS character_thumbnail_path,
                       (SELECT COUNT(*) FROM audio_takes t WHERE t.dialogue_character_id = dc.id) AS take_count,
                       (SELECT COUNT(*) FROM audio_variants v WHERE v.dialogue_character_id = dc.id) AS variant_count,
                       (SELECT t.id FROM audio_takes t WHERE t.dialogue_character_id = dc.id ORDER BY t.take_number DESC LIMIT 1) AS latest_take_id,
                       CASE
                           WHEN dc.selected_audio_type = 'reuse' AND dc.selected_audio_id IS NOT NULL THEN
                               (SELECT rl.duration_ms FROM audio_reuse_links rl WHERE rl.id = dc.selected_audio_id)
                           WHEN dc.selected_audio_type = 'variant' AND dc.selected_audio_id IS NOT NULL THEN
                               (SELECT v.duration_ms FROM audio_variants v WHERE v.id = dc.selected_audio_id)
                           ELSE
                               (SELECT t.duration_ms FROM audio_takes t WHERE t.id = COALESCE(dc.selected_audio_id, (SELECT t2.id FROM audio_takes t2 WHERE t2.dialogue_character_id = dc.id ORDER BY t2.take_number DESC LIMIT 1)))
                       END AS playable_duration_ms,
                       CASE
                           WHEN dc.selected_audio_type = 'reuse' AND dc.selected_audio_id IS NOT NULL THEN
                               (SELECT rl.file_path_snapshot FROM audio_reuse_links rl WHERE rl.id = dc.selected_audio_id)
                           WHEN dc.selected_audio_type = 'variant' AND dc.selected_audio_id IS NOT NULL THEN
                               (SELECT v.file_path FROM audio_variants v WHERE v.id = dc.selected_audio_id)
                           ELSE
                               (SELECT t.file_path FROM audio_takes t WHERE t.id = COALESCE(dc.selected_audio_id, (SELECT t2.id FROM audio_takes t2 WHERE t2.dialogue_character_id = dc.id ORDER BY t2.take_number DESC LIMIT 1)))
                       END AS playable_file_path,
                       CASE
                           WHEN dc.selected_audio_type = 'variant' AND dc.selected_audio_id IS NOT NULL THEN
                               (SELECT v.post_speed FROM audio_variants v WHERE v.id = dc.selected_audio_id)
                           ELSE NULL
                       END AS selected_variant_post_speed,
                       CASE
                           WHEN dc.selected_audio_type = 'reuse' AND dc.selected_audio_id IS NOT NULL THEN
                               (SELECT rl.source_project_name FROM audio_reuse_links rl WHERE rl.id = dc.selected_audio_id)
                           ELSE NULL
                       END AS reused_source_project_name,
                       CASE
                           WHEN dc.selected_audio_type = 'reuse' AND dc.selected_audio_id IS NOT NULL THEN
                               (SELECT rl.source_character_name FROM audio_reuse_links rl WHERE rl.id = dc.selected_audio_id)
                           ELSE NULL
                       END AS reused_source_character_name
                FROM dialogue_characters dc
                JOIN characters c ON c.id = dc.character_id
                WHERE dc.dialogue_id IN ({placeholders})
                ORDER BY c.sort_order ASC, c.name ASC
                """,
                d_ids,
            ).fetchall()
        by_dlg: dict[str, list[dict[str, Any]]] = {}
        for r in dc_rows:
            item = row_to_dc(r)
            item["character_slug"] = r["character_slug"]
            item["character_name"] = r["character_name"]
            item["character_thumbnail_path"] = r["character_thumbnail_path"]
            item["take_count"] = r["take_count"]
            item["variant_count"] = r["variant_count"]
            item["latest_take_id"] = r["latest_take_id"]
            if r["selected_audio_type"] == "reuse" and r["selected_audio_id"]:
                item["playable_audio_type"] = "reuse"
                item["playable_audio_id"] = r["selected_audio_id"]
                item["playable_take_id"] = r["latest_take_id"]
            elif r["selected_audio_type"] == "variant" and r["selected_audio_id"]:
                item["playable_audio_type"] = "variant"
                item["playable_audio_id"] = r["selected_audio_id"]
                item["playable_take_id"] = r["latest_take_id"]
            elif r["selected_audio_id"]:
                item["playable_audio_type"] = "take"
                item["playable_audio_id"] = r["selected_audio_id"]
                item["playable_take_id"] = r["selected_audio_id"]
            elif r["latest_take_id"]:
                item["playable_audio_type"] = "take"
                item["playable_audio_id"] = r["latest_take_id"]
                item["playable_take_id"] = r["latest_take_id"]
            else:
                item["playable_audio_type"] = None
                item["playable_audio_id"] = None
                item["playable_take_id"] = None
            item["playable_duration_ms"] = r["playable_duration_ms"]
            item["playable_file_path"] = r["playable_file_path"]
            item["selected_variant_post_speed"] = r["selected_variant_post_speed"]
            item["reused_source_project_name"] = r["reused_source_project_name"]
            item["reused_source_character_name"] = r["reused_source_character_name"]
            by_dlg.setdefault(item["dialogue_id"], []).append(item)
        for idx, d in enumerate(dialogues, start=1):
            d["order_index"] = idx
            d["assignments"] = by_dlg.get(d["id"], [])
        return dialogues

    def get_dialogue_order_index(self, project_id: str, dialogue_id: str) -> int:
        with self.db.readonly() as conn:
            rows = conn.execute(
                "SELECT id FROM dialogues WHERE project_id = ? ORDER BY sort_order ASC, created_at ASC",
                (project_id,),
            ).fetchall()
        for idx, r in enumerate(rows, start=1):
            if r["id"] == dialogue_id:
                return idx
        return 1

    def get_dialogue(self, dialogue_id: str) -> dict[str, Any] | None:
        with self.db.readonly() as conn:
            row = conn.execute("SELECT * FROM dialogues WHERE id = ?", (dialogue_id,)).fetchone()
            if not row:
                return None
            d = row_to_dialogue(row)
            dc_rows = conn.execute(
                """
                SELECT dc.*, c.slug AS character_slug, c.name AS character_name, c.thumbnail_path AS character_thumbnail_path,
                       (SELECT COUNT(*) FROM audio_takes t WHERE t.dialogue_character_id = dc.id) AS take_count
                FROM dialogue_characters dc
                JOIN characters c ON c.id = dc.character_id
                WHERE dc.dialogue_id = ?
                ORDER BY c.sort_order ASC, c.name ASC
                """,
                (dialogue_id,),
            ).fetchall()
            d["assignments"] = []
            for r in dc_rows:
                item = row_to_dc(r)
                item["character_slug"] = r["character_slug"]
                item["character_name"] = r["character_name"]
                item["character_thumbnail_path"] = r["character_thumbnail_path"]
                item["take_count"] = r["take_count"]
                d["assignments"].append(item)
            return d

    def create_dialogue(self, project_id: str, data: dict[str, Any]) -> dict[str, Any]:
        did = new_id()
        now = utc_now_iso()
        char_ids = list(data.get("character_ids") or [])
        if not char_ids and data.get("assign_unassigned_if_empty"):
            unassigned = self.ensure_system_unassigned_character()  # type: ignore[attr-defined]
            char_ids = [unassigned["id"]]
        with self.db.transaction() as conn:
            max_order = conn.execute(
                "SELECT COALESCE(MAX(sort_order), 0) AS m FROM dialogues WHERE project_id = ?",
                (project_id,),
            ).fetchone()["m"]
            sort_order = int(data.get("sort_order") if data.get("sort_order") is not None else max_order + 10)
            ext_id = str(data.get("external_id") or f"{(max_order // 10) + 1:04d}")
            conn.execute(
                """
                INSERT INTO dialogues (
                    id, project_id, external_id, category, original_text, text, tts_text,
                    original_speaker, scene_id, cut_id, sort_order, common_caption, common_speed,
                    source, source_url, citation_display_required, reference_notes,
                    motion_prompt, motion_prompt_ja, extended_motion_prompt, extended_motion_prompt_ja,
                    extra_metadata_json, tags_json, notes, import_source_id, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    did,
                    project_id,
                    ext_id,
                    data.get("category", ""),
                    data.get("original_text", ""),
                    data["text"],
                    data.get("tts_text"),
                    data.get("original_speaker", ""),
                    data.get("scene_id", ""),
                    data.get("cut_id", ""),
                    sort_order,
                    data.get("common_caption"),
                    data.get("common_speed"),
                    data.get("source", ""),
                    data.get("source_url", ""),
                    data.get("citation_display_required", ""),
                    data.get("reference_notes", ""),
                    data.get("motion_prompt", ""),
                    data.get("motion_prompt_ja", ""),
                    data.get("extended_motion_prompt", ""),
                    data.get("extended_motion_prompt_ja", ""),
                    dumps_json(data.get("extra_metadata", {})),
                    dumps_json(data.get("tags", [])),
                    data.get("notes", ""),
                    data.get("import_source_id"),
                    now,
                    now,
                ),
            )
            for cid in char_ids:
                preset_id = fetch_default_preset_id(conn, cid)
                conn.execute(
                    """
                    INSERT OR IGNORE INTO dialogue_characters (
                        id, dialogue_id, character_id, preset_id, caption_mode, caption, speed,
                        enabled, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                    """,
                    (
                        new_id(),
                        did,
                        cid,
                        preset_id,
                        data.get("caption_mode", "preset_plus_character_line"),
                        data.get("initial_caption"),
                        data.get("initial_speed"),
                        now,
                        now,
                    ),
                )
        return self.get_dialogue(did)  # type: ignore[return-value]

    def update_dialogue(self, dialogue_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        existing = self.get_dialogue(dialogue_id)
        if not existing:
            return None
        merged = {**existing, **patch}
        now = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE dialogues
                SET external_id = ?, category = ?, original_text = ?, text = ?, tts_text = ?,
                    original_speaker = ?, scene_id = ?, cut_id = ?, sort_order = ?,
                    common_caption = ?, common_speed = ?, source = ?, source_url = ?,
                    citation_display_required = ?, reference_notes = ?,
                    motion_prompt = ?, motion_prompt_ja = ?,
                    extended_motion_prompt = ?, extended_motion_prompt_ja = ?,
                    extra_metadata_json = ?, tags_json = ?, notes = ?, import_source_id = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    merged["external_id"],
                    merged["category"],
                    merged["original_text"],
                    merged["text"],
                    merged["tts_text"],
                    merged["original_speaker"],
                    merged["scene_id"],
                    merged["cut_id"],
                    int(merged["sort_order"]),
                    merged["common_caption"],
                    merged["common_speed"],
                    merged["source"],
                    merged["source_url"],
                    merged["citation_display_required"],
                    merged["reference_notes"],
                    merged["motion_prompt"],
                    merged["motion_prompt_ja"],
                    merged["extended_motion_prompt"],
                    merged["extended_motion_prompt_ja"],
                    dumps_json(merged["extra_metadata"]),
                    dumps_json(merged["tags"]),
                    merged["notes"],
                    merged.get("import_source_id"),
                    now,
                    dialogue_id,
                ),
            )
        return self.get_dialogue(dialogue_id)

    def delete_dialogue(self, dialogue_id: str) -> bool:
        with self.db.transaction() as conn:
            cur = conn.execute("DELETE FROM dialogues WHERE id = ?", (dialogue_id,))
            return cur.rowcount > 0

    def reorder_dialogues(self, project_id: str, dialogue_ids: list[str]) -> list[dict[str, Any]]:
        now = utc_now_iso()
        with self.db.transaction() as conn:
            rows = conn.execute(
                "SELECT id FROM dialogues WHERE project_id = ? ORDER BY sort_order ASC, created_at ASC",
                (project_id,),
            ).fetchall()
            ordered = normalize_reorder_ids([r["id"] for r in rows], dialogue_ids)
            for idx, did in enumerate(ordered, start=1):
                conn.execute(
                    "UPDATE dialogues SET sort_order = ?, updated_at = ? WHERE id = ? AND project_id = ?",
                    (idx * 10, now, did, project_id),
                )
            conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (now, project_id))
        return self.list_project_dialogues(project_id)

    def rename_project_category(
        self, project_id: str, old_category: str, new_category: str
    ) -> dict[str, Any]:
        old_clean = old_category.strip()
        new_clean = new_category.strip()
        if not old_clean:
            raise ValueError("変更元のカテゴリーを指定してください。")
        if old_clean == new_clean:
            return {"old_category": old_clean, "new_category": new_clean, "updated_count": 0}
        now = utc_now_iso()
        with self.db.transaction() as conn:
            cur = conn.execute(
                "UPDATE dialogues SET category = ?, updated_at = ? WHERE project_id = ? AND category = ?",
                (new_clean, now, project_id, old_clean),
            )
            updated_count = int(cur.rowcount or 0)
            if updated_count > 0:
                conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (now, project_id))
        return {
            "old_category": old_clean,
            "new_category": new_clean,
            "updated_count": updated_count,
        }

    def assign_character_to_dialogue(
        self, dialogue_id: str, character_id: str, data: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        opts = data or {}
        now = utc_now_iso()
        with self.db.transaction() as conn:
            existing = conn.execute(
                "SELECT * FROM dialogue_characters WHERE dialogue_id = ? AND character_id = ?",
                (dialogue_id, character_id),
            ).fetchone()
            if existing:
                return row_to_dc(existing)
            preset_id = opts.get("preset_id") or fetch_default_preset_id(conn, character_id)
            dc_id = new_id()
            conn.execute(
                """
                INSERT INTO dialogue_characters (
                    id, dialogue_id, character_id, preset_id, tts_text,
                    apply_dictionary_to_manual_tts, dictionary_enabled,
                    caption_mode, caption, emotion, acting_instruction,
                    duration_mode, speed, target_seconds, seed, enabled,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    dc_id,
                    dialogue_id,
                    character_id,
                    preset_id,
                    opts.get("tts_text"),
                    1 if opts.get("apply_dictionary_to_manual_tts", True) else 0,
                    1 if opts.get("dictionary_enabled", True) else 0,
                    opts.get("caption_mode", "preset_plus_character_line"),
                    opts.get("caption"),
                    opts.get("emotion", ""),
                    opts.get("acting_instruction", ""),
                    opts.get("duration_mode"),
                    opts.get("speed"),
                    opts.get("target_seconds"),
                    opts.get("seed"),
                    1 if opts.get("enabled", True) else 0,
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM dialogue_characters WHERE id = ?", (dc_id,)).fetchone()
        return row_to_dc(row)

    def get_dialogue_character(self, dc_id: str) -> dict[str, Any] | None:
        with self.db.readonly() as conn:
            row = conn.execute("SELECT * FROM dialogue_characters WHERE id = ?", (dc_id,)).fetchone()
        return row_to_dc(row) if row else None

    def update_dialogue_character(self, dc_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        existing = self.get_dialogue_character(dc_id)
        if not existing:
            return None
        merged = {**existing, **patch}
        now = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE dialogue_characters
                SET preset_id = ?, tts_text = ?, apply_dictionary_to_manual_tts = ?,
                    dictionary_enabled = ?, caption_mode = ?, caption = ?,
                    emotion = ?, acting_instruction = ?, duration_mode = ?,
                    speed = ?, target_seconds = ?, post_speed = ?, seed = ?,
                    inference_params_json = ?, enabled = ?, output_filename = ?,
                    review_status = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    merged["preset_id"],
                    merged["tts_text"],
                    1 if merged["apply_dictionary_to_manual_tts"] else 0,
                    1 if merged["dictionary_enabled"] else 0,
                    merged["caption_mode"],
                    merged["caption"],
                    merged["emotion"],
                    merged["acting_instruction"],
                    merged["duration_mode"],
                    merged["speed"],
                    merged["target_seconds"],
                    merged["post_speed"],
                    merged["seed"],
                    dumps_json(merged["inference_params"]),
                    1 if merged["enabled"] else 0,
                    merged["output_filename"],
                    merged["review_status"],
                    now,
                    dc_id,
                ),
            )
            row = conn.execute("SELECT * FROM dialogue_characters WHERE id = ?", (dc_id,)).fetchone()
        return row_to_dc(row)

    def delete_dialogue_character(self, dc_id: str) -> bool:
        with self.db.transaction() as conn:
            cur = conn.execute("DELETE FROM dialogue_characters WHERE id = ?", (dc_id,))
            return cur.rowcount > 0

    def bulk_assign_characters(
        self,
        project_id: str,
        dialogue_ids: list[str],
        character_ids: list[str],
    ) -> dict[str, Any]:
        """Idempotently create missing (dialogue, character) pairs in one transaction."""
        now = utc_now_iso()
        created_ids: list[str] = []
        skipped_count = 0

        with self.db.transaction() as conn:
            valid_dlg_set = {
                r["id"]
                for r in conn.execute("SELECT id FROM dialogues WHERE project_id = ?", (project_id,)).fetchall()
            }
            target_dlgs = [did for did in dict.fromkeys(dialogue_ids) if did in valid_dlg_set]

            valid_char_set = {
                r["id"]
                for r in conn.execute("SELECT id FROM characters WHERE archived = 0").fetchall()
            }
            target_chars = [cid for cid in dict.fromkeys(character_ids) if cid in valid_char_set]

            if not target_dlgs or not target_chars:
                return {"created_ids": [], "created_count": 0, "skipped_count": 0}

            default_preset_by_char = {cid: fetch_default_preset_id(conn, cid) for cid in target_chars}

            ph = ",".join("?" for _ in target_dlgs)
            existing_pairs = {
                (r["dialogue_id"], r["character_id"])
                for r in conn.execute(
                    f"SELECT dialogue_id, character_id FROM dialogue_characters WHERE dialogue_id IN ({ph})",
                    target_dlgs,
                ).fetchall()
            }

            for did in target_dlgs:
                for cid in target_chars:
                    if (did, cid) in existing_pairs:
                        skipped_count += 1
                        continue
                    dc_id = new_id()
                    conn.execute(
                        """
                        INSERT INTO dialogue_characters (
                            id, dialogue_id, character_id, preset_id, caption_mode,
                            enabled, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, 'preset_plus_character_line', 1, ?, ?)
                        """,
                        (dc_id, did, cid, default_preset_by_char.get(cid), now, now),
                    )
                    created_ids.append(dc_id)
                    existing_pairs.add((did, cid))

            if created_ids:
                conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (now, project_id))

        return {
            "created_ids": created_ids,
            "created_count": len(created_ids),
            "skipped_count": skipped_count,
        }

    def normalize_project_dialogue_ids(self, project_id: str, *, width: int = 4) -> dict[str, Any]:
        """Zero-pad pure-digit external_id values shorter than `width` (e.g. '3' -> '0003')."""
        pad_width = max(2, min(int(width), 8))
        now = utc_now_iso()
        updated_count = 0
        with self.db.transaction() as conn:
            rows = conn.execute(
                "SELECT id, external_id FROM dialogues WHERE project_id = ?",
                (project_id,),
            ).fetchall()
            for r in rows:
                raw = str(r["external_id"] or "").strip()
                if raw.isascii() and raw.isdigit() and len(raw) < pad_width:
                    padded = f"{int(raw):0{pad_width}d}"
                    if padded != raw:
                        conn.execute(
                            "UPDATE dialogues SET external_id = ?, updated_at = ? WHERE id = ?",
                            (padded, now, r["id"]),
                        )
                        updated_count += 1
            if updated_count > 0:
                conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (now, project_id))
        return {"updated_count": updated_count, "total_count": len(rows), "width": pad_width}

    def resolve_for_dialogue_character(
        self, dc_id: str, job_overrides: dict[str, Any] | None = None
    ) -> tuple[ResolvedGenerationConfig, dict[str, Any]]:
        dc = self.get_dialogue_character(dc_id)
        if not dc:
            raise KeyError(f"DialogueCharacter not found: {dc_id}")
        dlg = self.get_dialogue(dc["dialogue_id"])
        assert dlg is not None
        project = self.get_project(dlg["project_id"])  # type: ignore[attr-defined]
        assert project is not None
        character = self.get_character(dc["character_id"])  # type: ignore[attr-defined]
        assert character is not None
        if character.get("is_system"):
            preset = None
        else:
            preset = (
                self.get_preset(dc["preset_id"])  # type: ignore[attr-defined]
                if dc["preset_id"]
                else self.get_default_preset_for_character(dc["character_id"])  # type: ignore[attr-defined]
            )
        app_settings = self.get_app_settings()  # type: ignore[attr-defined]
        rules, excluded = self.load_effective_dictionary_rules(  # type: ignore[attr-defined]
            project_id=project["id"],
            preset_id=preset["id"] if preset else None,
            dialogue_id=dlg["id"],
            dialogue_character_id=dc["id"],
        )
        resolved = resolve_effective_config(
            app_settings=app_settings,
            project_defaults=project["default_settings"],
            preset=preset,
            dialogue=dlg,
            dialogue_character=dc,
            dictionary_rules=rules,
            excluded_entry_ids=excluded,
            job_overrides=job_overrides,
        )
        order_index = self.get_dialogue_order_index(project["id"], dlg["id"])
        context = {
            "project": project,
            "dialogue": dlg,
            "dialogue_character": dc,
            "character": character,
            "preset": preset,
            "order_index": order_index,
        }
        return resolved, context

    def bulk_edit_assignments(
        self,
        project_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        """Apply safe partial bulk edits across selected dialogue_characters & their dialogues in one transaction."""
        if not self.get_project(project_id):  # type: ignore[attr-defined]
            raise KeyError("プロジェクトが見つかりません。")
        dc_ids = list(dict.fromkeys(payload.get("dialogue_character_ids") or []))
        if not dc_ids:
            return {
                "project_id": project_id,
                "updated_assignment_count": 0,
                "updated_dialogue_count": 0,
                "updated_dialogue_character_ids": [],
            }

        now = utc_now_iso()
        updated_dc_ids: list[str] = []
        updated_dialogue_ids: set[str] = set()

        with self.db.transaction() as conn:
            placeholders = ",".join("?" for _ in dc_ids)
            rows = conn.execute(
                f"""
                SELECT dc.*, d.project_id AS dlg_project_id, d.tags_json AS dlg_tags_json
                FROM dialogue_characters dc
                JOIN dialogues d ON d.id = dc.dialogue_id
                WHERE dc.id IN ({placeholders}) AND d.project_id = ?
                """,
                [*dc_ids, project_id],
            ).fetchall()

            seen_dialogues: dict[str, list[str]] = {}
            for r in rows:
                dc_id = r["id"]
                dlg_id = r["dialogue_id"]
                seen_dialogues[dlg_id] = loads_json(r["dlg_tags_json"], [])

                sets: list[str] = []
                vals: list[Any] = []
                if payload.get("set_preset_id"):
                    sets.append("preset_id = ?")
                    vals.append(payload.get("preset_id") or None)
                if payload.get("caption_mode") is not None:
                    sets.append("caption_mode = ?")
                    vals.append(payload["caption_mode"])
                cap_action = payload.get("caption_action", "none")
                if cap_action == "replace":
                    sets.append("caption = ?")
                    vals.append(payload.get("caption_value") or "")
                elif cap_action == "clear":
                    sets.append("caption = NULL")
                elif cap_action == "append":
                    append_val = str(payload.get("caption_value") or "").strip()
                    if append_val:
                        existing_cap = (r["caption"] or "").strip()
                        merged = f"{existing_cap}, {append_val}" if existing_cap else append_val
                        sets.append("caption = ?")
                        vals.append(merged)
                if payload.get("set_duration_mode"):
                    sets.append("duration_mode = ?")
                    vals.append(payload.get("duration_mode") or None)
                if payload.get("set_speed"):
                    sets.append("speed = ?")
                    vals.append(payload.get("speed"))
                if payload.get("set_target_seconds"):
                    sets.append("target_seconds = ?")
                    vals.append(payload.get("target_seconds"))
                if payload.get("dictionary_enabled") is not None:
                    sets.append("dictionary_enabled = ?")
                    vals.append(1 if payload["dictionary_enabled"] else 0)
                if payload.get("enabled") is not None:
                    sets.append("enabled = ?")
                    vals.append(1 if payload["enabled"] else 0)
                if payload.get("set_emotion"):
                    sets.append("emotion = ?")
                    vals.append(str(payload.get("emotion") or "").strip())
                if payload.get("set_acting_instruction"):
                    sets.append("acting_instruction = ?")
                    vals.append(str(payload.get("acting_instruction") or "").strip())

                if sets:
                    sets.append("updated_at = ?")
                    vals.append(now)
                    vals.append(dc_id)
                    conn.execute(
                        f"UPDATE dialogue_characters SET {', '.join(sets)} WHERE id = ?",
                        vals,
                    )
                    updated_dc_ids.append(dc_id)

            need_dlg_update = (
                bool(payload.get("set_category"))
                or bool(payload.get("set_scene_id"))
                or payload.get("tags_action", "none") != "none"
            )
            if need_dlg_update:
                tags_action = payload.get("tags_action", "none")
                tags_val = [
                    str(t).strip() for t in (payload.get("tags_value") or []) if str(t).strip()
                ]
                for dlg_id, cur_tags in seen_dialogues.items():
                    d_sets: list[str] = []
                    d_vals: list[Any] = []
                    if payload.get("set_category"):
                        d_sets.append("category = ?")
                        d_vals.append(str(payload.get("category") or "").strip())
                    if payload.get("set_scene_id"):
                        d_sets.append("scene_id = ?")
                        d_vals.append(str(payload.get("scene_id") or "").strip())
                    if tags_action == "replace":
                        d_sets.append("tags_json = ?")
                        d_vals.append(dumps_json(list(dict.fromkeys(tags_val))))
                    elif tags_action == "add":
                        merged_tags = list(dict.fromkeys([*cur_tags, *tags_val]))
                        d_sets.append("tags_json = ?")
                        d_vals.append(dumps_json(merged_tags))
                    elif tags_action == "remove":
                        rem_set = set(tags_val)
                        kept_tags = [t for t in cur_tags if t not in rem_set]
                        d_sets.append("tags_json = ?")
                        d_vals.append(dumps_json(kept_tags))
                    if d_sets:
                        d_sets.append("updated_at = ?")
                        d_vals.append(now)
                        d_vals.append(dlg_id)
                        conn.execute(
                            f"UPDATE dialogues SET {', '.join(d_sets)} WHERE id = ?",
                            d_vals,
                        )
                        updated_dialogue_ids.add(dlg_id)

        return {
            "project_id": project_id,
            "updated_assignment_count": len(updated_dc_ids),
            "updated_dialogue_count": len(updated_dialogue_ids),
            "updated_dialogue_character_ids": updated_dc_ids,
        }
