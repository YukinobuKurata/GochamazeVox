"""Repository mixin for tabular import mapping presets and import source history."""
from __future__ import annotations

from typing import Any

from app.db.database import Database, dumps_json, new_id, utc_now_iso
from app.services.repositories.mappers import row_to_import_mapping, row_to_import_source


class ImportMetaRepositoryMixin:
    db: Database

    def list_import_mappings(self) -> list[dict[str, Any]]:
        with self.db.readonly() as conn:
            rows = conn.execute(
                "SELECT * FROM import_mappings ORDER BY is_builtin DESC, updated_at DESC, name ASC"
            ).fetchall()
        return [row_to_import_mapping(r) for r in rows]

    def get_import_mapping(self, mapping_id: str) -> dict[str, Any] | None:
        with self.db.readonly() as conn:
            r = conn.execute("SELECT * FROM import_mappings WHERE id = ?", (mapping_id,)).fetchone()
        return row_to_import_mapping(r) if r else None

    def create_import_mapping(self, data: dict[str, Any]) -> dict[str, Any]:
        mid = new_id()
        now = utc_now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO import_mappings (id, name, format_type, mapping_json, is_builtin, created_at, updated_at)
                VALUES (?, ?, ?, ?, 0, ?, ?)
                """,
                (
                    mid,
                    str(data["name"]).strip(),
                    str(data.get("format_type") or "wide"),
                    dumps_json(data.get("mapping") or {}),
                    now,
                    now,
                ),
            )
        return self.get_import_mapping(mid)  # type: ignore[return-value]

    def delete_import_mapping(self, mapping_id: str) -> bool:
        with self.db.transaction() as conn:
            cur = conn.execute(
                "DELETE FROM import_mappings WHERE id = ? AND is_builtin = 0", (mapping_id,)
            )
            return cur.rowcount > 0

    def record_import_source(self, project_id: str, data: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        src_type = str(data.get("source_type") or "csv").strip()
        src_ident = str(data.get("source_identifier") or "").strip()
        sheet_name = data.get("sheet_name")
        sheet_gid = data.get("sheet_gid")
        cell_range = data.get("cell_range")
        metadata = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}

        with self.db.transaction() as conn:
            existing = conn.execute(
                """
                SELECT id FROM import_sources
                WHERE project_id = ? AND source_type = ? AND source_identifier = ?
                  AND COALESCE(sheet_name, '') = COALESCE(?, '')
                  AND COALESCE(cell_range, '') = COALESCE(?, '')
                LIMIT 1
                """,
                (project_id, src_type, src_ident, sheet_name, cell_range),
            ).fetchone()
            if existing:
                sid = existing["id"]
                conn.execute(
                    """
                    UPDATE import_sources
                    SET sheet_gid = ?, metadata_json = ?, last_imported_at = ?
                    WHERE id = ?
                    """,
                    (sheet_gid, dumps_json(metadata), now, sid),
                )
            else:
                sid = new_id()
                conn.execute(
                    """
                    INSERT INTO import_sources (
                        id, project_id, source_type, source_identifier,
                        sheet_name, sheet_gid, cell_range, metadata_json,
                        last_imported_at, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        sid,
                        project_id,
                        src_type,
                        src_ident,
                        sheet_name,
                        sheet_gid,
                        cell_range,
                        dumps_json(metadata),
                        now,
                        now,
                    ),
                )
            r = conn.execute("SELECT * FROM import_sources WHERE id = ?", (sid,)).fetchone()
        return row_to_import_source(r)

    def list_project_import_sources(self, project_id: str) -> list[dict[str, Any]]:
        with self.db.readonly() as conn:
            rows = conn.execute(
                "SELECT * FROM import_sources WHERE project_id = ? ORDER BY last_imported_at DESC LIMIT 30",
                (project_id,),
            ).fetchall()
        return [row_to_import_source(r) for r in rows]
