"""Repository mixin for Projects CRUD and portable JSON export/import/duplicate."""
from __future__ import annotations

from typing import Any

from app.db.database import Database, dumps_json, new_id, utc_now_iso
from app.services.repositories.common import make_unique_import_name
from app.services.repositories.mappers import row_to_project


class ProjectRepositoryMixin:
    db: Database

    def list_projects(self, include_archived: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT * FROM projects"
        if not include_archived:
            sql += " WHERE archived = 0"
        sql += " ORDER BY updated_at DESC"
        with self.db.readonly() as conn:
            rows = conn.execute(sql).fetchall()
            out = []
            for r in rows:
                item = row_to_project(r)
                counts = conn.execute(
                    """
                    SELECT
                        (SELECT COUNT(*) FROM dialogues WHERE project_id = ?) AS dialogue_count,
                        (SELECT COUNT(*) FROM dialogue_characters dc JOIN dialogues d ON d.id = dc.dialogue_id WHERE d.project_id = ?) AS pair_count,
                        (SELECT COUNT(*) FROM dialogue_characters dc JOIN dialogues d ON d.id = dc.dialogue_id WHERE d.project_id = ? AND dc.generation_status = 'generated') AS generated_count
                    """,
                    (r["id"], r["id"], r["id"]),
                ).fetchone()
                item["dialogue_count"] = counts["dialogue_count"]
                item["pair_count"] = counts["pair_count"]
                item["generated_count"] = counts["generated_count"]
                out.append(item)
            return out

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        with self.db.readonly() as conn:
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return row_to_project(row) if row else None

    def create_project(self, data: dict[str, Any]) -> dict[str, Any]:
        pid = new_id()
        now = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO projects (
                    id, name, description, project_type, thumbnail_path,
                    tags_json, default_settings_json, output_dir, archived, notes,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                """,
                (
                    pid,
                    data["name"].strip(),
                    data.get("description", ""),
                    data.get("project_type", "video_script"),
                    data.get("thumbnail_path"),
                    dumps_json(data.get("tags", [])),
                    dumps_json(data.get("default_settings", {})),
                    data.get("output_dir"),
                    data.get("notes", ""),
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (pid,)).fetchone()
        return row_to_project(row)

    def update_project(self, project_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        existing = self.get_project(project_id)
        if not existing:
            return None
        merged = {**existing, **patch}
        now = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE projects
                SET name = ?, description = ?, project_type = ?, thumbnail_path = ?,
                    tags_json = ?, default_settings_json = ?, output_dir = ?,
                    archived = ?, notes = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    merged["name"].strip(),
                    merged["description"],
                    merged["project_type"],
                    merged["thumbnail_path"],
                    dumps_json(merged["tags"]),
                    dumps_json(merged["default_settings"]),
                    merged["output_dir"],
                    1 if merged["archived"] else 0,
                    merged["notes"],
                    now,
                    project_id,
                ),
            )
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return row_to_project(row)

    def delete_project(self, project_id: str) -> bool:
        with self.db.transaction() as conn:
            cur = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            return cur.rowcount > 0

    def export_project(self, project_id: str) -> dict[str, Any] | None:
        project = self.get_project(project_id)
        if not project:
            return None
        dialogues = self.list_project_dialogues(project_id)  # type: ignore[attr-defined]

        preset_names: dict[str, str] = {}
        dlg_overrides: dict[str, list[dict[str, Any]]] = {}
        dc_overrides: dict[str, list[dict[str, Any]]] = {}
        char_map: dict[str, dict[str, str]] = {}

        with self.db.readonly() as conn:
            for r in conn.execute("SELECT id, name FROM character_presets").fetchall():
                preset_names[r["id"]] = r["name"]

            dlg_ids = [d["id"] for d in dialogues]
            dc_ids = [a["id"] for d in dialogues for a in d["assignments"]]

            if dlg_ids:
                ph = ",".join("?" for _ in dlg_ids)
                for ov in conn.execute(
                    f"SELECT * FROM reading_overrides WHERE target_type = 'dialogue' AND target_id IN ({ph}) AND enabled = 1",
                    dlg_ids,
                ).fetchall():
                    dlg_overrides.setdefault(ov["target_id"], []).append(
                        {
                            "override_type": ov["override_type"],
                            "surface": ov["surface"],
                            "reading": ov["reading"],
                        }
                    )

            if dc_ids:
                ph = ",".join("?" for _ in dc_ids)
                for ov in conn.execute(
                    f"SELECT * FROM reading_overrides WHERE target_type = 'dialogue_character' AND target_id IN ({ph}) AND enabled = 1",
                    dc_ids,
                ).fetchall():
                    dc_overrides.setdefault(ov["target_id"], []).append(
                        {
                            "override_type": ov["override_type"],
                            "surface": ov["surface"],
                            "reading": ov["reading"],
                        }
                    )

        exported_dialogues: list[dict[str, Any]] = []
        for d in dialogues:
            exported_assignments: list[dict[str, Any]] = []
            for a in d["assignments"]:
                slug = a["character_slug"]
                char_map[slug] = {"slug": slug, "name": a["character_name"]}
                exported_assignments.append(
                    {
                        "character_slug": slug,
                        "character_name": a["character_name"],
                        "preset_name": preset_names.get(a["preset_id"]) if a["preset_id"] else None,
                        "tts_text": a["tts_text"],
                        "apply_dictionary_to_manual_tts": a["apply_dictionary_to_manual_tts"],
                        "dictionary_enabled": a["dictionary_enabled"],
                        "caption_mode": a["caption_mode"],
                        "caption": a["caption"],
                        "emotion": a["emotion"],
                        "acting_instruction": a["acting_instruction"],
                        "duration_mode": a["duration_mode"],
                        "speed": a["speed"],
                        "target_seconds": a["target_seconds"],
                        "post_speed": a["post_speed"],
                        "seed": a["seed"],
                        "inference_params": a["inference_params"],
                        "enabled": a["enabled"],
                        "output_filename": a["output_filename"],
                        "review_status": a["review_status"],
                        "reading_overrides": dc_overrides.get(a["id"], []),
                    }
                )
            exported_dialogues.append(
                {
                    "external_id": d["external_id"],
                    "category": d["category"],
                    "original_text": d["original_text"],
                    "text": d["text"],
                    "tts_text": d["tts_text"],
                    "original_speaker": d["original_speaker"],
                    "scene_id": d["scene_id"],
                    "cut_id": d["cut_id"],
                    "sort_order": d["sort_order"],
                    "common_caption": d["common_caption"],
                    "common_speed": d["common_speed"],
                    "source": d["source"],
                    "source_url": d["source_url"],
                    "citation_display_required": d["citation_display_required"],
                    "reference_notes": d["reference_notes"],
                    "motion_prompt": d["motion_prompt"],
                    "motion_prompt_ja": d["motion_prompt_ja"],
                    "extended_motion_prompt": d["extended_motion_prompt"],
                    "extended_motion_prompt_ja": d["extended_motion_prompt_ja"],
                    "extra_metadata": d["extra_metadata"],
                    "tags": d["tags"],
                    "notes": d["notes"],
                    "reading_overrides": dlg_overrides.get(d["id"], []),
                    "assignments": exported_assignments,
                }
            )

        return {
            "export_type": "irodori_project",
            "schema_version": 1,
            "exported_at": utc_now_iso(),
            "project": {
                "name": project["name"],
                "description": project["description"],
                "project_type": project["project_type"],
                "tags": list(project["tags"]),
                "default_settings": dict(project["default_settings"]),
                "notes": project["notes"],
            },
            "dictionary_assignments": [
                {
                    "dictionary_name": a["dictionary_name"],
                    "dictionary_scope": a["dictionary_scope"],
                    "priority": a["priority"],
                    "enabled": a["enabled"],
                }
                for a in self.list_dictionary_assignments("project", project_id)  # type: ignore[attr-defined]
            ],
            "characters": list(char_map.values()),
            "dialogues": exported_dialogues,
        }

    def import_project(
        self, payload: dict[str, Any], *, name_override: str | None = None
    ) -> dict[str, Any]:
        if not isinstance(payload, dict) or payload.get("export_type") != "irodori_project":
            raise ValueError("Irodori プロジェクト用の JSON ファイルではありません。")
        if int(payload.get("schema_version", 0)) != 1:
            raise ValueError(
                f"未対応のプロジェクトエクスポート形式です: schema_version={payload.get('schema_version')}"
            )
        proj_data = payload.get("project")
        if not isinstance(proj_data, dict):
            raise ValueError("プロジェクト情報が見つかりません。")
        raw_dialogues = payload.get("dialogues")
        if not isinstance(raw_dialogues, list):
            raise ValueError("セリフ一覧の形式が不正です。")

        existing_project_names = {p["name"] for p in self.list_projects(include_archived=True)}
        raw_name = (name_override or "").strip() or str(proj_data.get("name") or "インポートプロジェクト").strip()
        final_name = (
            raw_name
            if name_override
            else make_unique_import_name(raw_name, existing_project_names)
        )

        proj_type = str(proj_data.get("project_type") or "video_script")
        if proj_type not in {"video_script", "voice_library"}:
            proj_type = "video_script"

        existing_chars = self.list_characters(include_archived=True)  # type: ignore[attr-defined]
        chars_by_slug = {c["slug"].lower(): c for c in existing_chars}
        created_characters: list[str] = []

        def _ensure_character(slug: str, display_name: str) -> dict[str, Any]:
            key = (slug or "").strip().lower()
            if key in chars_by_slug:
                return chars_by_slug[key]
            safe_slug = (
                "".join(ch if (ch.isalnum() or ch in "_-") else "_" for ch in (slug or "char")).strip("_")
                or "char"
            )
            cand_slug = safe_slug
            idx = 2
            while cand_slug.lower() in chars_by_slug:
                cand_slug = f"{safe_slug}_{idx}"
                idx += 1
            created = self.create_character(  # type: ignore[attr-defined]
                {
                    "slug": cand_slug,
                    "name": (display_name or cand_slug).strip(),
                    "description": "プロジェクトインポート時に自動作成",
                }
            )
            chars_by_slug[cand_slug.lower()] = created
            if key:
                chars_by_slug[key] = created
            created_characters.append(created["slug"])
            return created

        for cinfo in payload.get("characters") or []:
            if isinstance(cinfo, dict) and cinfo.get("slug"):
                _ensure_character(str(cinfo["slug"]), str(cinfo.get("name") or cinfo["slug"]))

        new_project = self.create_project(
            {
                "name": final_name,
                "description": str(proj_data.get("description") or ""),
                "project_type": proj_type,
                "tags": list(proj_data.get("tags") or []),
                "default_settings": dict(proj_data.get("default_settings") or {}),
                "notes": str(proj_data.get("notes") or ""),
            }
        )

        raw_dict_assigns = payload.get("dictionary_assignments") or []
        if isinstance(raw_dict_assigns, list) and raw_dict_assigns:
            all_dicts = self.list_dictionaries(include_archived=False)  # type: ignore[attr-defined]
            dicts_by_name = {d["name"]: d for d in all_dicts}
            restored_assigns: list[dict[str, Any]] = []
            for da in raw_dict_assigns:
                if not isinstance(da, dict):
                    continue
                d_name = str(da.get("dictionary_name") or "").strip()
                matched_d = dicts_by_name.get(d_name)
                if matched_d:
                    restored_assigns.append(
                        {
                            "dictionary_id": matched_d["id"],
                            "priority": int(da.get("priority", 100)),
                            "enabled": bool(da.get("enabled", True)),
                        }
                    )
            if restored_assigns:
                self.set_dictionary_assignments("project", new_project["id"], restored_assigns)  # type: ignore[attr-defined]

        imported_dialogues = 0
        imported_assignments = 0
        for idx, ditem in enumerate(raw_dialogues):
            if not isinstance(ditem, dict) or not str(ditem.get("text") or "").strip():
                continue
            dlg = self.create_dialogue(  # type: ignore[attr-defined]
                new_project["id"],
                {
                    "external_id": ditem.get("external_id") or f"{idx + 1:04d}",
                    "category": str(ditem.get("category") or ""),
                    "original_text": str(ditem.get("original_text") or ""),
                    "text": str(ditem["text"]),
                    "tts_text": ditem.get("tts_text"),
                    "original_speaker": str(ditem.get("original_speaker") or ""),
                    "scene_id": str(ditem.get("scene_id") or ""),
                    "cut_id": str(ditem.get("cut_id") or ""),
                    "sort_order": int(ditem.get("sort_order") if ditem.get("sort_order") is not None else (idx + 1) * 10),
                    "common_caption": ditem.get("common_caption"),
                    "common_speed": ditem.get("common_speed"),
                    "source": str(ditem.get("source") or ""),
                    "source_url": str(ditem.get("source_url") or ""),
                    "citation_display_required": str(ditem.get("citation_display_required") or ""),
                    "reference_notes": str(ditem.get("reference_notes") or ""),
                    "motion_prompt": str(ditem.get("motion_prompt") or ""),
                    "motion_prompt_ja": str(ditem.get("motion_prompt_ja") or ""),
                    "extended_motion_prompt": str(ditem.get("extended_motion_prompt") or ""),
                    "extended_motion_prompt_ja": str(ditem.get("extended_motion_prompt_ja") or ""),
                    "extra_metadata": dict(ditem.get("extra_metadata") or {}),
                    "tags": list(ditem.get("tags") or []),
                    "notes": str(ditem.get("notes") or ""),
                    "character_ids": [],
                },
            )
            imported_dialogues += 1

            for ov in ditem.get("reading_overrides") or []:
                if isinstance(ov, dict) and ov.get("surface") and ov.get("reading"):
                    self.add_reading_override(  # type: ignore[attr-defined]
                        target_type="dialogue",
                        target_id=dlg["id"],
                        surface=str(ov["surface"]),
                        reading=str(ov["reading"]),
                    )

            for aitem in ditem.get("assignments") or []:
                if not isinstance(aitem, dict):
                    continue
                char_obj = _ensure_character(
                    str(aitem.get("character_slug") or "char"),
                    str(aitem.get("character_name") or aitem.get("character_slug") or "キャラクター"),
                )
                preset_id: str | None = None
                wanted_preset_name = aitem.get("preset_name")
                if wanted_preset_name:
                    matched_p = next(
                        (p for p in char_obj["presets"] if p["name"] == wanted_preset_name),
                        None,
                    )
                    if matched_p:
                        preset_id = matched_p["id"]
                dc = self.assign_character_to_dialogue(  # type: ignore[attr-defined]
                    dlg["id"],
                    char_obj["id"],
                    {
                        "preset_id": preset_id,
                        "tts_text": aitem.get("tts_text"),
                        "apply_dictionary_to_manual_tts": aitem.get("apply_dictionary_to_manual_tts", True),
                        "dictionary_enabled": aitem.get("dictionary_enabled", True),
                        "caption_mode": aitem.get("caption_mode") or "preset_plus_character_line",
                        "caption": aitem.get("caption"),
                        "emotion": str(aitem.get("emotion") or ""),
                        "acting_instruction": str(aitem.get("acting_instruction") or ""),
                        "duration_mode": aitem.get("duration_mode"),
                        "speed": aitem.get("speed"),
                        "target_seconds": aitem.get("target_seconds"),
                        "seed": aitem.get("seed"),
                        "enabled": aitem.get("enabled", True),
                    },
                )
                if aitem.get("inference_params") or aitem.get("output_filename") or aitem.get("post_speed") is not None:
                    self.update_dialogue_character(  # type: ignore[attr-defined]
                        dc["id"],
                        {
                            "inference_params": dict(aitem.get("inference_params") or {}),
                            "output_filename": aitem.get("output_filename"),
                            "post_speed": aitem.get("post_speed"),
                        },
                    )
                for ov in aitem.get("reading_overrides") or []:
                    if isinstance(ov, dict) and ov.get("surface") and ov.get("reading"):
                        self.add_reading_override(  # type: ignore[attr-defined]
                            target_type="dialogue_character",
                            target_id=dc["id"],
                            surface=str(ov["surface"]),
                            reading=str(ov["reading"]),
                        )
                imported_assignments += 1

        return {
            "project": self.get_project(new_project["id"]),
            "imported_dialogues": imported_dialogues,
            "imported_assignments": imported_assignments,
            "created_characters": created_characters,
        }

    def duplicate_project(
        self, project_id: str, *, name_override: str | None = None
    ) -> dict[str, Any] | None:
        exported = self.export_project(project_id)
        if not exported:
            return None
        orig_name = str(exported["project"].get("name") or "プロジェクト").strip()
        target_name = (name_override or "").strip() or f"{orig_name} (コピー)"
        return self.import_project(exported, name_override=target_name)
