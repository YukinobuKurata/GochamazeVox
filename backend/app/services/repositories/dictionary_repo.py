"""Repository mixin for Dictionaries, Entries, Assignments, 6-tier Rule Loading, and Reading Overrides."""
from __future__ import annotations

from typing import Any

from app.db.database import Database, dumps_json, loads_json, new_id, utc_now_iso
from app.services.dictionary_service import SCOPE_TO_TIER, DictionaryRule
from app.services.repositories.common import VALID_DICTIONARY_SCOPES, validate_dictionary_scope
from app.services.repositories.mappers import row_to_dictionary_entry


class DictionaryRepositoryMixin:
    db: Database

    def list_dictionaries(self, include_archived: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT * FROM dictionaries"
        if not include_archived:
            sql += " WHERE archived = 0"
        sql += " ORDER BY CASE scope WHEN 'global' THEN 0 WHEN 'domain' THEN 1 WHEN 'character' THEN 2 WHEN 'project' THEN 3 ELSE 4 END ASC, priority ASC, name ASC"
        with self.db.readonly() as conn:
            rows = conn.execute(sql).fetchall()
            assign_rows = conn.execute(
                "SELECT dictionary_id, target_type, target_id FROM dictionary_assignments WHERE enabled = 1"
            ).fetchall()
            proj_assigns: dict[str, list[str]] = {}
            preset_assigns: dict[str, list[str]] = {}
            for ar in assign_rows:
                if ar["target_type"] == "project":
                    proj_assigns.setdefault(ar["dictionary_id"], []).append(ar["target_id"])
                elif ar["target_type"] == "preset":
                    preset_assigns.setdefault(ar["dictionary_id"], []).append(ar["target_id"])

            out = []
            for r in rows:
                did = r["id"]
                cnt = conn.execute(
                    "SELECT COUNT(*) AS c FROM dictionary_entries WHERE dictionary_id = ?",
                    (did,),
                ).fetchone()["c"]
                p_ids = proj_assigns.get(did, [])
                pr_ids = preset_assigns.get(did, [])
                out.append(
                    {
                        "id": did,
                        "name": r["name"],
                        "scope": r["scope"],
                        "description": r["description"],
                        "enabled": bool(r["enabled"]),
                        "priority": r["priority"],
                        "version": r["version"],
                        "archived": bool(r["archived"]),
                        "entry_count": cnt,
                        "assigned_project_count": len(p_ids),
                        "assigned_preset_count": len(pr_ids),
                        "assigned_project_ids": p_ids,
                        "assigned_preset_ids": pr_ids,
                        "created_at": r["created_at"],
                        "updated_at": r["updated_at"],
                    }
                )
            return out

    def get_dictionary(self, dictionary_id: str) -> dict[str, Any] | None:
        return next(
            (d for d in self.list_dictionaries(include_archived=True) if d["id"] == dictionary_id),
            None,
        )

    def create_dictionary(self, data: dict[str, Any]) -> dict[str, Any]:
        did = new_id()
        now = utc_now_iso()
        name = str(data["name"]).strip()
        if not name:
            raise ValueError("辞書名を入力してください。")
        scope = validate_dictionary_scope(str(data.get("scope", "domain")))
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO dictionaries (id, name, scope, description, enabled, priority, version, archived, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, 0, ?, ?)
                """,
                (
                    did,
                    name,
                    scope,
                    str(data.get("description", "")),
                    1 if data.get("enabled", True) else 0,
                    int(data.get("priority", 100)),
                    now,
                    now,
                ),
            )
            assign_proj = data.get("assign_project_id")
            if assign_proj:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO dictionary_assignments (id, dictionary_id, target_type, target_id, priority, enabled)
                    VALUES (?, ?, 'project', ?, ?, 1)
                    """,
                    (new_id(), did, str(assign_proj), int(data.get("priority", 100))),
                )
            assign_preset = data.get("assign_preset_id")
            if assign_preset:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO dictionary_assignments (id, dictionary_id, target_type, target_id, priority, enabled)
                    VALUES (?, ?, 'preset', ?, ?, 1)
                    """,
                    (new_id(), did, str(assign_preset), int(data.get("priority", 100))),
                )
        created = self.get_dictionary(did)
        assert created is not None
        return created

    def update_dictionary(self, dictionary_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        existing = self.get_dictionary(dictionary_id)
        if not existing:
            return None
        name = str(patch["name"]).strip() if "name" in patch and patch["name"] is not None else existing["name"]
        if not name:
            raise ValueError("辞書名を入力してください。")
        scope = validate_dictionary_scope(
            str(patch["scope"]) if "scope" in patch and patch["scope"] is not None else existing["scope"]
        )
        description = str(patch.get("description", existing["description"]))
        enabled = bool(patch["enabled"]) if "enabled" in patch and patch["enabled"] is not None else existing["enabled"]
        priority = int(patch["priority"]) if "priority" in patch and patch["priority"] is not None else int(existing["priority"])
        archived = bool(patch["archived"]) if "archived" in patch and patch["archived"] is not None else existing["archived"]
        now = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE dictionaries
                SET name = ?, scope = ?, description = ?, enabled = ?, priority = ?, archived = ?,
                    version = version + 1, updated_at = ?
                WHERE id = ?
                """,
                (name, scope, description, 1 if enabled else 0, priority, 1 if archived else 0, now, dictionary_id),
            )
        return self.get_dictionary(dictionary_id)

    def duplicate_dictionary(self, dictionary_id: str, new_name: str | None = None) -> dict[str, Any] | None:
        src = self.get_dictionary(dictionary_id)
        if not src:
            return None
        dup_name = (new_name or "").strip() or f"{src['name']} (複製)"
        created = self.create_dictionary(
            {
                "name": dup_name,
                "scope": src["scope"] if src["scope"] != "global" else "domain",
                "description": src["description"],
                "enabled": src["enabled"],
                "priority": src["priority"],
            }
        )
        entries = self.list_dictionary_entries(dictionary_id)
        now = utc_now_iso()
        with self.db.transaction() as conn:
            for e in entries:
                conn.execute(
                    """
                    INSERT INTO dictionary_entries (
                        id, dictionary_id, surface, reading, category, tags_json,
                        priority, match_type, enabled, notes, source, source_url,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        new_id(),
                        created["id"],
                        e["surface"],
                        e["reading"],
                        e["category"],
                        dumps_json(e["tags"]),
                        int(e["priority"]),
                        e["match_type"],
                        1 if e["enabled"] else 0,
                        e["notes"],
                        e["source"],
                        e["source_url"],
                        now,
                        now,
                    ),
                )
        return self.get_dictionary(created["id"])

    def delete_dictionary(self, dictionary_id: str) -> bool:
        target = self.get_dictionary(dictionary_id)
        if not target:
            return False
        if target["scope"] == "global":
            other_globals = [
                d
                for d in self.list_dictionaries(include_archived=False)
                if d["scope"] == "global" and d["id"] != dictionary_id
            ]
            if not other_globals:
                raise ValueError("最後の共通辞書（global）は削除できません。無効化または項目編集をご利用ください。")
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM dictionaries WHERE id = ?", (dictionary_id,))
        return True

    def duplicate_dictionary_entry(self, entry_id: str) -> dict[str, Any] | None:
        with self.db.readonly() as conn:
            row = conn.execute("SELECT * FROM dictionary_entries WHERE id = ?", (entry_id,)).fetchone()
        if not row:
            return None
        return self.create_dictionary_entry(
            row["dictionary_id"],
            {
                "surface": row["surface"],
                "reading": row["reading"],
                "category": row["category"],
                "tags": loads_json(row["tags_json"], []),
                "priority": int(row["priority"]),
                "match_type": row["match_type"],
                "enabled": bool(row["enabled"]),
                "notes": row["notes"],
                "source": row["source"],
                "source_url": row["source_url"],
            },
        )

    def bulk_update_dictionary_entries(
        self,
        dictionary_id: str,
        entry_ids: list[str],
        *,
        action: str,
        category: str | None = None,
    ) -> dict[str, Any]:
        if not entry_ids:
            return {"updated_count": 0}
        now = utc_now_iso()
        ph = ",".join("?" for _ in entry_ids)
        with self.db.transaction() as conn:
            if action == "enable":
                cur = conn.execute(
                    f"UPDATE dictionary_entries SET enabled = 1, updated_at = ? WHERE dictionary_id = ? AND id IN ({ph})",
                    [now, dictionary_id, *entry_ids],
                )
            elif action == "disable":
                cur = conn.execute(
                    f"UPDATE dictionary_entries SET enabled = 0, updated_at = ? WHERE dictionary_id = ? AND id IN ({ph})",
                    [now, dictionary_id, *entry_ids],
                )
            elif action == "set_category":
                cur = conn.execute(
                    f"UPDATE dictionary_entries SET category = ?, updated_at = ? WHERE dictionary_id = ? AND id IN ({ph})",
                    [str(category or "").strip(), now, dictionary_id, *entry_ids],
                )
            elif action == "delete":
                cur = conn.execute(
                    f"DELETE FROM dictionary_entries WHERE dictionary_id = ? AND id IN ({ph})",
                    [dictionary_id, *entry_ids],
                )
            else:
                raise ValueError(f"未対応の一括操作です: {action}")
            affected = int(cur.rowcount or 0)
            if affected > 0:
                conn.execute(
                    "UPDATE dictionaries SET version = version + 1, updated_at = ? WHERE id = ?",
                    (now, dictionary_id),
                )
        return {"updated_count": affected, "action": action}

    def list_dictionary_assignments(self, target_type: str, target_id: str) -> list[dict[str, Any]]:
        with self.db.readonly() as conn:
            rows = conn.execute(
                """
                SELECT da.*, d.name AS dictionary_name, d.scope AS dictionary_scope,
                       d.enabled AS dictionary_enabled, d.archived AS dictionary_archived
                FROM dictionary_assignments da
                JOIN dictionaries d ON d.id = da.dictionary_id
                WHERE da.target_type = ? AND da.target_id = ? AND d.archived = 0
                ORDER BY da.priority ASC, d.name ASC
                """,
                (target_type, target_id),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "dictionary_id": r["dictionary_id"],
                "dictionary_name": r["dictionary_name"],
                "dictionary_scope": r["dictionary_scope"],
                "dictionary_enabled": bool(r["dictionary_enabled"]),
                "target_type": r["target_type"],
                "target_id": r["target_id"],
                "priority": int(r["priority"]),
                "enabled": bool(r["enabled"]),
            }
            for r in rows
        ]

    def set_dictionary_assignments(
        self,
        target_type: str,
        target_id: str,
        assignments: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        if target_type not in {"app", "project", "preset"}:
            raise ValueError(f"不正な割当対象種別です: {target_type}")
        with self.db.transaction() as conn:
            conn.execute(
                "DELETE FROM dictionary_assignments WHERE target_type = ? AND target_id = ?",
                (target_type, target_id),
            )
            seen: set[str] = set()
            enabled_ids: list[str] = []
            for idx, item in enumerate(assignments):
                did = str(item["dictionary_id"])
                if did in seen:
                    continue
                seen.add(did)
                prio = int(item.get("priority", (idx + 1) * 10))
                en = bool(item.get("enabled", True))
                conn.execute(
                    """
                    INSERT INTO dictionary_assignments (id, dictionary_id, target_type, target_id, priority, enabled)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (new_id(), did, target_type, target_id, prio, 1 if en else 0),
                )
                if en:
                    enabled_ids.append(did)
            if target_type == "preset":
                conn.execute(
                    "UPDATE character_presets SET dictionary_ids_json = ?, updated_at = ? WHERE id = ?",
                    (dumps_json(enabled_ids), utc_now_iso(), target_id),
                )
        return self.list_dictionary_assignments(target_type, target_id)

    def list_dictionary_entries(self, dictionary_id: str) -> list[dict[str, Any]]:
        with self.db.readonly() as conn:
            rows = conn.execute(
                "SELECT * FROM dictionary_entries WHERE dictionary_id = ? ORDER BY priority ASC, length(surface) DESC, surface ASC",
                (dictionary_id,),
            ).fetchall()
        return [row_to_dictionary_entry(r) for r in rows]

    def create_dictionary_entry(self, dictionary_id: str, data: dict[str, Any]) -> dict[str, Any]:
        eid = new_id()
        now = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO dictionary_entries (
                    id, dictionary_id, surface, reading, category, tags_json,
                    priority, match_type, enabled, notes, source, source_url,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    eid,
                    dictionary_id,
                    data["surface"],
                    data["reading"],
                    data.get("category", ""),
                    dumps_json(data.get("tags", [])),
                    int(data.get("priority", 100)),
                    data.get("match_type", "exact"),
                    1 if data.get("enabled", True) else 0,
                    data.get("notes", ""),
                    data.get("source", ""),
                    data.get("source_url", ""),
                    now,
                    now,
                ),
            )
            conn.execute(
                "UPDATE dictionaries SET version = version + 1, updated_at = ? WHERE id = ?",
                (now, dictionary_id),
            )
            row = conn.execute("SELECT * FROM dictionary_entries WHERE id = ?", (eid,)).fetchone()
        return row_to_dictionary_entry(row)

    def update_dictionary_entry(self, entry_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        now = utc_now_iso()
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM dictionary_entries WHERE id = ?", (entry_id,)).fetchone()
            if not row:
                return None
            surface = patch.get("surface", row["surface"])
            reading = patch.get("reading", row["reading"])
            category = patch.get("category", row["category"])
            tags = patch["tags"] if "tags" in patch else loads_json(row["tags_json"], [])
            priority = int(patch.get("priority", row["priority"]))
            match_type = patch.get("match_type", row["match_type"])
            enabled = patch["enabled"] if "enabled" in patch else bool(row["enabled"])
            notes = patch.get("notes", row["notes"])
            source = patch.get("source", row["source"])
            source_url = patch.get("source_url", row["source_url"])
            conn.execute(
                """
                UPDATE dictionary_entries
                SET surface = ?, reading = ?, category = ?, tags_json = ?,
                    priority = ?, match_type = ?, enabled = ?, notes = ?,
                    source = ?, source_url = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    surface,
                    reading,
                    category,
                    dumps_json(tags),
                    priority,
                    match_type,
                    1 if enabled else 0,
                    notes,
                    source,
                    source_url,
                    now,
                    entry_id,
                ),
            )
            conn.execute(
                "UPDATE dictionaries SET version = version + 1, updated_at = ? WHERE id = ?",
                (now, row["dictionary_id"]),
            )
            updated = conn.execute("SELECT * FROM dictionary_entries WHERE id = ?", (entry_id,)).fetchone()
        return row_to_dictionary_entry(updated)

    def delete_dictionary_entry(self, entry_id: str) -> bool:
        now = utc_now_iso()
        with self.db.transaction() as conn:
            row = conn.execute("SELECT dictionary_id FROM dictionary_entries WHERE id = ?", (entry_id,)).fetchone()
            if not row:
                return False
            conn.execute("DELETE FROM dictionary_entries WHERE id = ?", (entry_id,))
            conn.execute(
                "UPDATE dictionaries SET version = version + 1, updated_at = ? WHERE id = ?",
                (now, row["dictionary_id"]),
            )
            return True

    def _serialize_dictionary_for_export(self, dict_row: dict[str, Any]) -> dict[str, Any]:
        entries = self.list_dictionary_entries(dict_row["id"])
        return {
            "name": dict_row["name"],
            "scope": dict_row["scope"],
            "description": dict_row.get("description", ""),
            "priority": int(dict_row.get("priority", 100)),
            "enabled": bool(dict_row.get("enabled", True)),
            "entries": [
                {
                    "surface": e["surface"],
                    "reading": e["reading"],
                    "category": e.get("category", ""),
                    "tags": list(e.get("tags") or []),
                    "priority": int(e.get("priority", 100)),
                    "match_type": e.get("match_type", "exact"),
                    "enabled": bool(e.get("enabled", True)),
                    "notes": e.get("notes", ""),
                    "source": e.get("source", ""),
                    "source_url": e.get("source_url", ""),
                }
                for e in entries
            ],
        }

    def export_dictionary(self, dictionary_id: str) -> dict[str, Any] | None:
        dicts = self.list_dictionaries(include_archived=False)
        target = next((d for d in dicts if d["id"] == dictionary_id), None)
        if not target:
            return None
        return {
            "export_type": "irodori_dictionary",
            "schema_version": 1,
            "exported_at": utc_now_iso(),
            "dictionaries": [self._serialize_dictionary_for_export(target)],
        }

    def export_all_dictionaries(self) -> dict[str, Any]:
        dicts = self.list_dictionaries(include_archived=False)
        return {
            "export_type": "irodori_dictionary",
            "schema_version": 1,
            "exported_at": utc_now_iso(),
            "dictionaries": [self._serialize_dictionary_for_export(d) for d in dicts],
        }

    def import_dictionaries(
        self,
        payload: dict[str, Any],
        *,
        target_dictionary_id: str | None = None,
        mode: str = "merge_skip",
    ) -> dict[str, Any]:
        if not isinstance(payload, dict) or payload.get("export_type") != "irodori_dictionary":
            raise ValueError("Irodori 辞書形式の JSON ファイルではありません。")
        raw_dicts = payload.get("dictionaries")
        if not isinstance(raw_dicts, list) or len(raw_dicts) == 0:
            raise ValueError("インポート対象の辞書データが含まれていません。")
        if mode not in {"merge_skip", "merge_overwrite", "create_new"}:
            raise ValueError(f"不正なインポートモードです: {mode}")

        existing_dicts = self.list_dictionaries(include_archived=False)
        by_id = {d["id"]: d for d in existing_dicts}
        by_name = {d["name"]: d for d in existing_dicts}

        imported_dict_ids: list[str] = []
        added_entries = 0
        updated_entries = 0
        skipped_entries = 0

        for item in raw_dicts:
            if not isinstance(item, dict):
                continue
            d_name = str(item.get("name") or "インポート辞書").strip() or "インポート辞書"
            d_scope = str(item.get("scope") or "domain")
            if d_scope not in VALID_DICTIONARY_SCOPES:
                d_scope = "domain"

            dest_dict: dict[str, Any] | None = None
            if mode == "create_new":
                dest_dict = self.create_dictionary(
                    {
                        "name": d_name,
                        "scope": d_scope if d_scope != "global" else "domain",
                        "description": str(item.get("description") or ""),
                        "priority": int(item.get("priority", 100)),
                        "enabled": bool(item.get("enabled", True)),
                    }
                )
            else:
                if target_dictionary_id and len(raw_dicts) == 1 and target_dictionary_id in by_id:
                    dest_dict = by_id[target_dictionary_id]
                elif d_name in by_name:
                    dest_dict = by_name[d_name]
                elif target_dictionary_id and target_dictionary_id in by_id:
                    dest_dict = by_id[target_dictionary_id]
                else:
                    dest_dict = self.create_dictionary(
                        {
                            "name": d_name,
                            "scope": d_scope,
                            "description": str(item.get("description") or ""),
                            "priority": int(item.get("priority", 100)),
                            "enabled": bool(item.get("enabled", True)),
                        }
                    )
                    by_id[dest_dict["id"]] = dest_dict
                    by_name[dest_dict["name"]] = dest_dict

            dest_id = dest_dict["id"]
            if dest_id not in imported_dict_ids:
                imported_dict_ids.append(dest_id)

            current_entries = self.list_dictionary_entries(dest_id)
            existing_map: dict[tuple[str, str], dict[str, Any]] = {
                (e["surface"], e["match_type"]): e for e in current_entries
            }

            raw_entries = item.get("entries") or []
            if not isinstance(raw_entries, list):
                continue
            for entry in raw_entries:
                if not isinstance(entry, dict):
                    continue
                surf = str(entry.get("surface") or "").strip()
                read = str(entry.get("reading") or "").strip()
                if not surf or not read:
                    continue
                mtype = str(entry.get("match_type") or "exact")
                if mtype not in {"exact", "word_boundary", "case_insensitive"}:
                    mtype = "exact"
                key = (surf, mtype)
                existing_entry = existing_map.get(key)
                if existing_entry is not None:
                    if mode == "merge_overwrite":
                        self.update_dictionary_entry(
                            existing_entry["id"],
                            {
                                "reading": read,
                                "category": str(entry.get("category") or ""),
                                "tags": list(entry.get("tags") or []),
                                "priority": int(entry.get("priority", 100)),
                                "enabled": bool(entry.get("enabled", True)),
                                "notes": str(entry.get("notes") or ""),
                                "source": str(entry.get("source") or ""),
                                "source_url": str(entry.get("source_url") or ""),
                            },
                        )
                        updated_entries += 1
                    else:
                        skipped_entries += 1
                else:
                    created_e = self.create_dictionary_entry(
                        dest_id,
                        {
                            "surface": surf,
                            "reading": read,
                            "category": str(entry.get("category") or ""),
                            "tags": list(entry.get("tags") or []),
                            "priority": int(entry.get("priority", 100)),
                            "match_type": mtype,
                            "enabled": bool(entry.get("enabled", True)),
                            "notes": str(entry.get("notes") or ""),
                            "source": str(entry.get("source") or ""),
                            "source_url": str(entry.get("source_url") or ""),
                        },
                    )
                    existing_map[key] = created_e
                    added_entries += 1

        return {
            "imported_dictionary_ids": imported_dict_ids,
            "dictionary_count": len(imported_dict_ids),
            "added_entries": added_entries,
            "updated_entries": updated_entries,
            "skipped_entries": skipped_entries,
        }

    def load_effective_dictionary_rules(
        self,
        *,
        project_id: str | None = None,
        preset_id: str | None = None,
        dialogue_id: str | None = None,
        dialogue_character_id: str | None = None,
        explicit_dictionary_ids: list[str] | None = None,
    ) -> tuple[list[DictionaryRule], set[str]]:
        """Load effective dictionary rules following strict Policy 2 & 6-tier precedence."""
        rules: list[DictionaryRule] = []
        excluded: set[str] = set()
        with self.db.readonly() as conn:
            dict_rows = conn.execute(
                "SELECT * FROM dictionaries WHERE enabled = 1 AND archived = 0 ORDER BY priority ASC"
            ).fetchall()
            dicts_by_id = {r["id"]: r for r in dict_rows}
            active_dicts: dict[str, tuple[int, int]] = {}

            def _register_dict(did: str, tier: int, dict_prio: int) -> None:
                if did not in dicts_by_id:
                    return
                prev = active_dicts.get(did)
                if prev is None or (tier, dict_prio) < prev:
                    active_dicts[did] = (tier, dict_prio)

            for d in dict_rows:
                if d["scope"] == "global":
                    _register_dict(d["id"], SCOPE_TO_TIER["global"], int(d["priority"]))

            if explicit_dictionary_ids is not None:
                for did in explicit_dictionary_ids:
                    d = dicts_by_id.get(did)
                    if d is not None:
                        _register_dict(did, SCOPE_TO_TIER.get(d["scope"], 5), int(d["priority"]))
            else:
                if project_id:
                    p_assigns = conn.execute(
                        "SELECT dictionary_id, priority FROM dictionary_assignments WHERE target_type = 'project' AND target_id = ? AND enabled = 1",
                        (project_id,),
                    ).fetchall()
                    for ar in p_assigns:
                        d = dicts_by_id.get(ar["dictionary_id"])
                        if d is not None and d["scope"] in {"project", "domain"}:
                            _register_dict(d["id"], SCOPE_TO_TIER[d["scope"]], int(ar["priority"]))

                if preset_id:
                    pr_assigns = conn.execute(
                        "SELECT dictionary_id, priority FROM dictionary_assignments WHERE target_type = 'preset' AND target_id = ? AND enabled = 1",
                        (preset_id,),
                    ).fetchall()
                    assigned_preset_dids: set[str] = set()
                    for ar in pr_assigns:
                        d = dicts_by_id.get(ar["dictionary_id"])
                        if d is None:
                            continue
                        assigned_preset_dids.add(d["id"])
                        if d["scope"] in {"character", "domain"}:
                            _register_dict(d["id"], SCOPE_TO_TIER[d["scope"]], int(ar["priority"]))

                    pr_row = conn.execute(
                        "SELECT dictionary_ids_json FROM character_presets WHERE id = ?",
                        (preset_id,),
                    ).fetchone()
                    if pr_row:
                        for did in loads_json(pr_row["dictionary_ids_json"], []):
                            if did in assigned_preset_dids:
                                continue
                            d = dicts_by_id.get(did)
                            if d is not None and d["scope"] in {"character", "domain"}:
                                _register_dict(d["id"], SCOPE_TO_TIER[d["scope"]], int(d["priority"]))

            for did, (tier, dict_prio) in active_dicts.items():
                d = dicts_by_id[did]
                entry_rows = conn.execute(
                    "SELECT * FROM dictionary_entries WHERE dictionary_id = ? AND enabled = 1",
                    (did,),
                ).fetchall()
                for e in entry_rows:
                    rules.append(
                        DictionaryRule(
                            entry_id=e["id"],
                            dictionary_id=did,
                            dictionary_name=d["name"],
                            dictionary_version=int(d["version"]),
                            surface=e["surface"],
                            reading=e["reading"],
                            tier=tier,
                            priority=int(e["priority"]),
                            match_type=e["match_type"],
                            dict_priority=dict_prio,
                        )
                    )

            for ttype, tid, tier in (
                ("dialogue", dialogue_id, 2),
                ("dialogue_character", dialogue_character_id, 1),
            ):
                if not tid:
                    continue
                ov_rows = conn.execute(
                    "SELECT * FROM reading_overrides WHERE target_type = ? AND target_id = ? AND enabled = 1",
                    (ttype, tid),
                ).fetchall()
                for ov in ov_rows:
                    if ov["override_type"] == "exclude_entry" and ov["excluded_entry_id"]:
                        excluded.add(ov["excluded_entry_id"])
                    elif ov["override_type"] == "replace" and ov["surface"]:
                        rules.append(
                            DictionaryRule(
                                entry_id=f"override:{ov['id']}",
                                dictionary_id=f"override:{ttype}",
                                dictionary_name=(
                                    "このセリフ×キャラ固有上書き"
                                    if ttype == "dialogue_character"
                                    else "このセリフ共通上書き"
                                ),
                                dictionary_version=1,
                                surface=ov["surface"],
                                reading=ov["reading"],
                                tier=tier,
                                priority=1,
                                match_type="exact",
                                dict_priority=1,
                            )
                        )
        return rules, excluded

    def add_reading_override(
        self,
        *,
        target_type: str,
        target_id: str,
        surface: str,
        reading: str,
    ) -> dict[str, Any]:
        oid = new_id()
        now = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO reading_overrides (
                    id, target_type, target_id, override_type, surface, reading, enabled, created_at
                ) VALUES (?, ?, ?, 'replace', ?, ?, 1, ?)
                """,
                (oid, target_type, target_id, surface, reading, now),
            )
        return {
            "id": oid,
            "target_type": target_type,
            "target_id": target_id,
            "override_type": "replace",
            "surface": surface,
            "reading": reading,
            "excluded_entry_id": None,
            "enabled": True,
            "created_at": now,
        }

    def add_exclude_entry_override(
        self,
        *,
        target_type: str,
        target_id: str,
        excluded_entry_id: str,
    ) -> dict[str, Any]:
        with self.db.readonly() as conn:
            existing = conn.execute(
                """
                SELECT * FROM reading_overrides
                WHERE target_type = ? AND target_id = ? AND override_type = 'exclude_entry' AND excluded_entry_id = ?
                """,
                (target_type, target_id, excluded_entry_id),
            ).fetchone()
            if existing:
                return {
                    "id": existing["id"],
                    "target_type": existing["target_type"],
                    "target_id": existing["target_id"],
                    "override_type": "exclude_entry",
                    "surface": existing["surface"],
                    "reading": existing["reading"],
                    "excluded_entry_id": existing["excluded_entry_id"],
                    "enabled": bool(existing["enabled"]),
                    "created_at": existing["created_at"],
                }
            entry = conn.execute(
                "SELECT surface, reading FROM dictionary_entries WHERE id = ?",
                (excluded_entry_id,),
            ).fetchone()
            surf = entry["surface"] if entry else ""
            read = entry["reading"] if entry else ""

        oid = new_id()
        now = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO reading_overrides (
                    id, target_type, target_id, override_type, surface, reading, excluded_entry_id, enabled, created_at
                ) VALUES (?, ?, ?, 'exclude_entry', ?, ?, ?, 1, ?)
                """,
                (oid, target_type, target_id, surf, read, excluded_entry_id, now),
            )
        return {
            "id": oid,
            "target_type": target_type,
            "target_id": target_id,
            "override_type": "exclude_entry",
            "surface": surf,
            "reading": read,
            "excluded_entry_id": excluded_entry_id,
            "enabled": True,
            "created_at": now,
        }

    def list_reading_overrides_for_dc(self, dc_id: str) -> list[dict[str, Any]]:
        dc = self.get_dialogue_character(dc_id)  # type: ignore[attr-defined]
        if not dc:
            return []
        dialogue_id = dc["dialogue_id"]
        out: list[dict[str, Any]] = []
        with self.db.readonly() as conn:
            rows = conn.execute(
                """
                SELECT ro.*, de.surface AS entry_surface, de.reading AS entry_reading, d.name AS entry_dictionary_name
                FROM reading_overrides ro
                LEFT JOIN dictionary_entries de ON de.id = ro.excluded_entry_id
                LEFT JOIN dictionaries d ON d.id = de.dictionary_id
                WHERE (ro.target_type = 'dialogue_character' AND ro.target_id = ?)
                   OR (ro.target_type = 'dialogue' AND ro.target_id = ?)
                ORDER BY CASE ro.target_type WHEN 'dialogue_character' THEN 0 ELSE 1 END ASC, ro.created_at DESC
                """,
                (dc_id, dialogue_id),
            ).fetchall()
            for r in rows:
                out.append(
                    {
                        "id": r["id"],
                        "target_type": r["target_type"],
                        "target_id": r["target_id"],
                        "override_type": r["override_type"],
                        "surface": r["surface"] or r["entry_surface"] or "",
                        "reading": r["reading"] or r["entry_reading"] or "",
                        "excluded_entry_id": r["excluded_entry_id"],
                        "excluded_dictionary_name": r["entry_dictionary_name"],
                        "enabled": bool(r["enabled"]),
                        "created_at": r["created_at"],
                    }
                )
        return out

    def delete_reading_override(self, override_id: str) -> bool:
        with self.db.transaction() as conn:
            cur = conn.execute("DELETE FROM reading_overrides WHERE id = ?", (override_id,))
            return (cur.rowcount or 0) > 0
