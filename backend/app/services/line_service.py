"""Lines and takes for the work screen: list with computed state, edit, order, adopt, rate.

Every edit updates ``lines.updated_at`` (D-31): the import and write-back previews use it to see
that the app changed after a preview was made.
"""
from __future__ import annotations

import logging
import math
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.config import AppPaths
from app.core.errors import AppError
from app.core.security import is_within
from app.db.database import Database, dumps_json, loads_json, utc_now_iso
from app.domain.fingerprint import (
    changed_parts,
    combine,
    fingerprint_parts,
    variant_ack,
    variant_changes,
)
from app.domain.voice import resolve_voice
from app.services import repo
from app.services.dictionary_service import ProjectReading
from app.services.review import Review
from app.services.settings_service import SettingsService
from app.sync.columns import EDITABLE
from app.sync.values import app_value, normalize, state

log = logging.getLogger(__name__)

EDITABLE_FIELDS = {
    "speaker", "voice_caption", "text", "reading", "ref_set_name", "style_caption", "speed", "seed",
    "generate", "cfg_override_json", "dict_enabled", "dict_on_reading", "dict_excludes_json",
}
TEXT_FIELDS = {"speaker", "voice_caption", "text", "reading", "ref_set_name", "style_caption"}
MAX_TEXT = 4000
SPEED_RANGE = (0.25, 4.0)
CFG_KEYS = ("text", "speaker", "voice", "style", "tag")
BULK_SET_FIELDS = {"speaker", "ref_set_name", "style_caption", "speed", "voice_caption"}


def model_fingerprint(settings: dict[str, Any]) -> dict[str, Any]:
    """The ``model`` part of the fingerprint (docs/ARCHITECTURE.md chapter 5). Used by generation too."""
    if settings["model_kind"] == "pdd4":
        return {"kind": "pdd4", "num_steps": 4, "guidance": "distilled"}
    return {"kind": settings["model_kind"], "num_steps": "default", "guidance": "independent"}


def _variant(conditions: dict) -> dict | None:
    variant = conditions.get("variant")
    if (isinstance(variant, dict) and variant.get("version") == 1
            and isinstance(variant.get("original"), dict) and isinstance(variant.get("source"), dict)
            and isinstance(variant.get("id"), str)):
        return variant
    return None


def model_label(kind: str) -> str:
    if kind == "pdd4":
        return "Irodori-TTS v5-Small PDD 4step (DeNA)"
    return "Irodori-TTS v5-Small" + (" (INT8)" if kind == "int8" else "")


class LineService:
    def __init__(self, db: Database, paths: AppPaths, settings: SettingsService) -> None:
        self.db = db
        self.paths = paths
        self.settings = settings

    # ------------------------------------------------------------------------------ list
    def list(self, project_id: str) -> dict[str, Any]:
        settings = self.settings.get_all()
        with self.db.readonly() as conn:
            if conn.execute("SELECT 1 FROM projects WHERE id = ? AND deleted_at IS NULL", (project_id,)).fetchone() is None:
                raise AppError("not_found", status=404, params={"what": "project"})
            lines = [dict(r) for r in conn.execute(
                "SELECT * FROM lines WHERE project_id = ? AND deleted_at IS NULL ORDER BY order_value, created_at, rowid", (project_id,))]
            dictionary = ProjectReading(conn, project_id)
            baselines: dict[str, dict[str, str]] = {}
            for r in conn.execute("SELECT b.line_id, b.column_key, b.value FROM line_baseline b JOIN lines l ON l.id = b.line_id WHERE l.project_id = ?", (project_id,)):
                baselines.setdefault(r["line_id"], {})[r["column_key"]] = r["value"]
            stats: dict[str, dict[str, Any]] = {}
            for r in conn.execute(
                "SELECT t.line_id, COUNT(*) AS n, SUM(CASE WHEN t.rejected = 0 AND t.rating IS NULL THEN 1 ELSE 0 END) AS unrated, "
                "SUM(t.rejected) AS rejected, MAX(CASE WHEN t.rejected = 0 THEN t.rating END) AS best "
                "FROM takes t JOIN lines l ON l.id = t.line_id WHERE l.project_id = ? AND t.file_deleted_at IS NULL GROUP BY t.line_id", (project_id,)):
                stats[r["line_id"]] = dict(r)
            adopted = {r["id"]: dict(r) for r in conn.execute(
                "SELECT t.id, t.duration_sec, t.take_no, t.fingerprint, t.fingerprint_parts_json, t.conditions_json FROM takes t "
                "JOIN lines l ON l.adopted_take_id = t.id WHERE l.project_id = ? AND t.file_deleted_at IS NULL", (project_id,))}
            latest = {r["line_id"]: dict(r) for r in conn.execute(
                "SELECT t.id, t.take_no, t.line_id, t.rejected, t.fingerprint, t.fingerprint_parts_json, t.conditions_json FROM takes t JOIN lines l ON l.id = t.line_id "
                "WHERE l.project_id = ? AND t.file_deleted_at IS NULL AND t.take_no = (SELECT MAX(take_no) FROM takes WHERE line_id = t.line_id AND file_deleted_at IS NULL)", (project_id,))}
            best = {r["line_id"]: dict(r) for r in conn.execute(
                "SELECT id, take_no, line_id FROM ("
                "SELECT t.id, t.take_no, t.line_id, ROW_NUMBER() OVER (PARTITION BY t.line_id "
                "ORDER BY t.rating DESC, t.take_no DESC) AS rank "
                "FROM takes t JOIN lines l ON l.id = t.line_id WHERE l.project_id = ? AND l.deleted_at IS NULL "
                "AND t.file_deleted_at IS NULL AND t.rejected = 0 AND t.rating IS NOT NULL) WHERE rank = 1", (project_id,))}
            failed = {r["line_id"] for r in conn.execute(
                "SELECT line_id FROM (SELECT line_id, status, ROW_NUMBER() OVER (PARTITION BY line_id "
                "ORDER BY created_at DESC, rowid DESC) AS rank FROM generation_jobs "
                "WHERE project_id = ? AND kind = 'line') WHERE rank = 1 AND status = 'failed'", (project_id,))}
            characters: dict[str, Any] = {}
            avatars: dict[str, dict[str, Any]] = {}
            for line in lines:
                name = line["speaker"].strip()
                if name and name not in characters:
                    characters[name] = repo.find_character(conn, name, self.paths.data_dir)
                    row = conn.execute("SELECT id, slug, display_name, image_rel_path, voice_mode FROM characters WHERE TRIM(display_name) = ? AND deleted_at IS NULL", (name,)).fetchone()
                    avatars[name] = dict(row) if row else {}
        generating = self._generating_lines()
        out = []
        for line in lines:
            character = characters.get(line["speaker"].strip())
            plan = resolve_voice(repo.line_input(line), character, model_kind=settings["model_kind"])
            take = adopted.get(line["adopted_take_id"])
            reference = take or latest.get(line["id"])
            adopted_variant = None
            stale_reasons: list[str] = []
            current_fp = None
            if reference is not None:
                spoken = dictionary.apply(line)
                conditions = loads_json(reference["conditions_json"], {})
                variant = _variant(conditions)
                parts = self._comparison_parts(line, character, settings, spoken, plan,
                                               conditions if variant and not take else None)
                current_fp = combine(parts)
                if variant:
                    if take:
                        adopted_variant = {
                            "id": variant["id"], "speed": conditions["speed"],
                            "style_caption": conditions["request"]["style_caption"],
                            "model_kind": conditions["model"]["kind"],
                        }
                    if line["stale_ack_fingerprint"] != variant_ack(line, parts, reference["id"]):
                        stale_reasons = variant_changes(loads_json(reference["fingerprint_parts_json"], {}),
                                                        parts, line, variant)
                elif current_fp != reference["fingerprint"] and current_fp != line["stale_ack_fingerprint"]:
                    stale_reasons = changed_parts(loads_json(reference["fingerprint_parts_json"], {}), parts)
            stat = stats.get(line["id"], {})
            playable = take or best.get(line["id"]) or latest.get(line["id"])
            play_kind = "adopted" if take else "best" if line["id"] in best else "latest"
            base = baselines.get(line["id"], {})
            unsynced = self._unsynced(line, base)
            avatar = avatars.get(line["speaker"].strip()) or {}
            out.append({
                "id": line["id"], "source_id": line["source_id_text"], "order": line["order_value"], "generate": bool(line["generate"]),
                "speaker": line["speaker"], "text": line["text"], "reading": line["reading"], "voice_caption": line["voice_caption"],
                "ref_set_name": line["ref_set_name"], "style_caption": line["style_caption"], "speed": line["speed"], "seed": line["seed"],
                "origin": line["origin"], "in_source": bool(line["in_source"]),
                "passthrough": loads_json(line["passthrough_json"], []),
                "cfg_override": loads_json(line["cfg_override_json"], {}),
                "adopted_take_id": line["adopted_take_id"], "adopted_take_no": take["take_no"] if take else None,
                "duration": take["duration_sec"] if take else None,
                "playback": {"id": playable["id"], "take_no": playable["take_no"], "kind": play_kind,
                             "rejected": bool(playable.get("rejected"))} if playable else None,
                "failed": line["id"] in failed,
                "takes": stat.get("n", 0), "unrated": stat.get("unrated") or 0, "rejected": stat.get("rejected") or 0, "best_rating": stat.get("best"),
                "adopted_variant": adopted_variant,
                "stale": stale_reasons, "unsynced": unsynced, "generating": line["id"] in generating,
                "voice": {"mode": plan.mode, "error": plan.error, "warnings": plan.warnings},
                "character": {
                    "slug": avatar["slug"], "image": bool(avatar["image_rel_path"]), "voice_mode": avatar["voice_mode"],
                    "image_url": f"/api/v1/characters/{avatar['id']}/image" if avatar["image_rel_path"] else None,
                } if avatar else None,
                "dict_enabled": bool(line["dict_enabled"]), "dict_on_reading": bool(line["dict_on_reading"]),
            })
        return {"lines": out, "model": {"kind": settings["model_kind"], "label": model_label(settings["model_kind"])}}

    def _unsynced(self, line: dict[str, Any], base: dict[str, str]) -> list[str]:
        """Editable columns whose app value differs from the last synced value (SYNC_DESIGN 1-1)."""
        if "id" not in base:
            return ["new"] if line["origin"] == "app" else []
        changed = []
        for key in EDITABLE:
            if key not in base:
                continue
            if state(key, normalize(key, base[key]), normalize(key, base[key]), app_value(key, line)) == "app_only":
                changed.append(key)
        return changed

    def _generating_lines(self) -> set[str]:
        with self.db.readonly() as conn:
            return {r[0] for r in conn.execute("SELECT line_id FROM generation_jobs WHERE status IN ('queued', 'running', 'paused') AND line_id IS NOT NULL")}

    # ------------------------------------------------------------------------------ edit
    def _line(self, conn: Any, line_id: str) -> dict[str, Any]:
        row = conn.execute("SELECT * FROM lines WHERE id = ? AND deleted_at IS NULL", (line_id,)).fetchone()
        if row is None:
            raise AppError("not_found", status=404, params={"what": "line"})
        return dict(row)

    def _validate(self, changes: dict[str, Any]) -> dict[str, Any]:
        clean: dict[str, Any] = {}
        for key, value in changes.items():
            if key not in EDITABLE_FIELDS:
                raise AppError("unsupported_field", status=422, params={"field": key})
            if key in TEXT_FIELDS:
                if not isinstance(value, str) or len(value) > MAX_TEXT:
                    raise AppError("validation_error", status=422, params={"fields": [key]})
                clean[key] = value.replace("\r\n", "\n").strip() if key != "reading" else value.replace("\r\n", "\n").strip()
            elif key == "speed":
                if value in (None, ""):
                    clean[key] = None
                elif isinstance(value, int | float) and not isinstance(value, bool) and SPEED_RANGE[0] <= value <= SPEED_RANGE[1]:
                    clean[key] = float(value)
                else:
                    raise AppError("validation_error", status=422, params={"fields": [key]})
            elif key == "seed":
                if value in (None, ""):
                    clean[key] = None
                elif isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 2**62:
                    clean[key] = int(value)
                else:
                    raise AppError("validation_error", status=422, params={"fields": [key]})
            elif key in ("generate", "dict_enabled", "dict_on_reading"):
                if not isinstance(value, bool):
                    raise AppError("validation_error", status=422, params={"fields": [key]})
                clean[key] = int(value)
            elif key == "cfg_override_json":
                if not isinstance(value, dict) or any(k not in CFG_KEYS or not isinstance(v, int | float) or not 0 <= v <= 10 for k, v in value.items()):
                    raise AppError("validation_error", status=422, params={"fields": [key]})
                clean[key] = dumps_json({k: float(v) for k, v in value.items()})
            elif key == "dict_excludes_json":
                if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                    raise AppError("validation_error", status=422, params={"fields": [key]})
                clean[key] = dumps_json(value)
        return clean

    def patch(self, line_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        clean = self._validate(changes)
        if not clean:
            return {"id": line_id}
        sets = ", ".join(f"{k} = ?" for k in clean)
        with self.db.transaction() as conn:
            self._line(conn, line_id)
            conn.execute(f"UPDATE lines SET {sets}, updated_at = ? WHERE id = ?", (*clean.values(), _stamp(), line_id))
        return {"id": line_id}

    def update_reviewed(self, project_id: str, edits: list[dict], review: Review) -> dict:
        diff, versions, updates = {}, {}, {}
        with self.db.transaction() as conn:
            if not conn.execute("SELECT 1 FROM projects WHERE id=? AND deleted_at IS NULL", (project_id,)).fetchone():
                raise AppError("not_found", status=404)
            for edit in edits:
                lid = edit["line_id"]
                row = self._line(conn, lid)
                if row["project_id"] != project_id or lid in versions:
                    raise AppError("validation_error", status=422)
                versions[lid] = row["updated_at"]
                clean = self._validate(edit["changes"])
                if not clean or not set(clean) <= {"reading", "speaker", "text", "style_caption", "ref_set_name", "speed", "seed"}:
                    raise AppError("validation_error", status=422)
                changes = {key: value for key, value in clean.items() if row[key] != value}
                if changes:
                    updates[lid] = changes
                    diff[lid] = {key: [row[key], value] for key, value in changes.items()}
            preview = review.preview(diff, [project_id, versions, edits])
            if preview:
                return preview
            for lid, changes in updates.items():
                assignments = ", ".join(f"{key}=?" for key in changes)
                conn.execute(f"UPDATE lines SET {assignments},updated_at=? WHERE id=?",
                             (*changes.values(), _stamp(), lid))
        return {"updated": list(updates)}

    def next_source_id(self, conn: Any, project_id: str) -> str:
        numbers = [int(r[0]) for r in conn.execute("SELECT source_id_text FROM lines WHERE project_id = ?", (project_id,)) if str(r[0]).isdigit()]
        return str(max(numbers, default=0) + 1)

    def add(self, project_id: str, *, after_id: str | None = None, **values: Any) -> dict[str, Any]:
        clean = self._validate(values) if values else {}
        with self.db.transaction() as conn:
            if conn.execute("SELECT 1 FROM projects WHERE id = ? AND deleted_at IS NULL", (project_id,)).fetchone() is None:
                raise AppError("not_found", status=404, params={"what": "project"})
            order = self._order_after(conn, project_id, after_id)
            created = repo.create_line(conn, project_id, source_id_text=self.next_source_id(conn, project_id), order_value=order,
                                       order_text="", origin="app", in_source=1, **clean)
        return {"id": created["id"], "source_id": created["source_id_text"], "order": order}

    def duplicate(self, line_id: str) -> dict[str, Any]:
        with self.db.transaction() as conn:
            line = self._line(conn, line_id)
            return self._duplicate_lines(conn, line["project_id"], [line_id])[0]

    def duplicate_many(self, project_id: str, line_ids: list[str]) -> dict[str, Any]:
        with self.db.transaction() as conn:
            copies = self._duplicate_lines(conn, project_id, line_ids)
        return {"ids": [line["id"] for line in copies]}

    def _duplicate_lines(self, conn: Any, project_id: str, line_ids: list[str]) -> list[dict[str, Any]]:
        if conn.execute("SELECT 1 FROM projects WHERE id = ? AND deleted_at IS NULL", (project_id,)).fetchone() is None:
            raise AppError("not_found", status=404, params={"what": "project"})
        ids = set(line_ids)
        originals = [row for row in conn.execute(
            "SELECT * FROM lines WHERE project_id = ? AND deleted_at IS NULL ORDER BY order_value, created_at, rowid",
            (project_id,),
        ) if row["id"] in ids]
        if len(originals) != len(ids):
            raise AppError("not_found", status=404, params={"what": "line"})
        next_id = int(self.next_source_id(conn, project_id))
        copies = []
        for index, line in enumerate(originals):
            order = self._order_after(conn, project_id, line["id"], distinct=True)
            values = {key: line[key] for key in EDITABLE_FIELDS | {"passthrough_json"}}
            created = repo.create_line(conn, project_id, source_id_text=str(next_id + index), order_value=order,
                                       origin="app", in_source=1, **values)
            copies.append({"id": created["id"], "source_id": created["source_id_text"], "order": order})
        return copies

    def _parse_paste(self, conn: Any, project_id: str, text: str, *, renumber_duplicates: bool = False) -> dict[str, Any]:
        """Parse pasted text as a headered table (TSV/CSV, same columns as import) or simple lines (P-3, P-8)."""
        from app.sources import csv_source
        from app.sync.columns import map_header
        from app.sync.values import clean_text, line_fields

        if not text.strip():
            return {"mode": "simple", "items": [], "skipped": 0, "renumbered": 0, "columns": [], "passthrough": []}

        for delimiter in ("\t", ","):
            table = csv_source.parse_delimited(text, delimiter=delimiter)
            if table is None:
                continue
            header = map_header(table.header)
            if len(header.known) < 2 or not ({"text", "reading"} & set(header.known)):
                continue
            data_rows = [row for row in table.rows if not row.is_empty()]
            if len(data_rows) > 2000:
                raise AppError("validation_error", status=422, params={"fields": ["text"]})
            seen_keys = {r[0] for r in conn.execute("SELECT match_key FROM lines WHERE project_id = ?", (project_id,))}
            id_index = header.index("id")
            items: list[dict[str, Any]] = []
            skipped = 0
            renumbered = 0
            for row in data_rows:
                id_text = clean_text(row.get(id_index).value) if id_index is not None else ""
                if id_text:
                    key = repo.match_key(id_text)
                    if key in seen_keys:
                        if renumber_duplicates:
                            id_text = ""
                            renumbered += 1
                        else:
                            skipped += 1
                            continue
                    else:
                        seen_keys.add(key)
                values: dict[str, Any] = {}
                for col_key in EDITABLE:
                    col_index = header.index(col_key)
                    if col_index is None:
                        continue
                    parsed = line_fields(col_key, row.get(col_index).value)
                    if not parsed:
                        continue
                    for field_key, field_val in parsed.items():
                        if field_key in TEXT_FIELDS and isinstance(field_val, str):
                            values[field_key] = field_val[:MAX_TEXT]
                        elif field_key == "speed" and field_val is not None:
                            if SPEED_RANGE[0] <= field_val <= SPEED_RANGE[1]:
                                values[field_key] = float(field_val)
                        elif field_key == "seed" and field_val is not None:
                            if 0 <= field_val < 2**62:
                                values[field_key] = int(field_val)
                        else:
                            values[field_key] = field_val
                passthrough = [[name, row.get(idx).value] for idx, name in header.passthrough]
                items.append({"id_text": id_text, "values": values, "passthrough": passthrough})
            known_names = [table.header[i] for _, i in sorted(header.known.items(), key=lambda kv: kv[1])]
            pass_names = [name for _, name in header.passthrough]
            return {
                "mode": "table",
                "items": items,
                "skipped": skipped,
                "renumbered": renumbered,
                "columns": known_names,
                "passthrough": pass_names,
            }

        rows = [r for r in text.replace("\r\n", "\n").replace("\r", "\n").split("\n") if r.strip()]
        if len(rows) > 2000:
            raise AppError("validation_error", status=422, params={"fields": ["text"]})
        items = []
        for row in rows:
            speaker, line_text = "", row.strip()
            for sep in ("\t", "：", ":"):
                if sep in row:
                    head, tail = row.split(sep, 1)
                    if 0 < len(head.strip()) <= 30 and tail.strip():
                        speaker, line_text = head.strip(), tail.strip()
                        break
            items.append({"id_text": "", "values": {"speaker": speaker, "text": line_text[:MAX_TEXT]}, "passthrough": []})
        return {"mode": "simple", "items": items, "skipped": 0, "renumbered": 0, "columns": [], "passthrough": []}

    def paste_preview(self, project_id: str, text: str, *, renumber_duplicates: bool = False) -> dict[str, Any]:
        """Count how many pasted lines would be added vs skipped or renumbered for duplicate IDs (P-3, P-8)."""
        with self.db.readonly() as conn:
            if conn.execute("SELECT 1 FROM projects WHERE id = ? AND deleted_at IS NULL", (project_id,)).fetchone() is None:
                raise AppError("not_found", status=404, params={"what": "project"})
            parsed = self._parse_paste(conn, project_id, text, renumber_duplicates=renumber_duplicates)
        return {
            "mode": parsed["mode"],
            "add": len(parsed["items"]),
            "skip": parsed["skipped"],
            "renumbered": parsed["renumbered"],
            "columns": parsed["columns"],
            "passthrough": parsed["passthrough"],
        }

    def paste(self, project_id: str, text: str, *, review: Review | None = None, after_id: str | None = None, renumber_duplicates: bool = False) -> dict[str, Any]:
        """``after_id`` is accepted for older callers but ignored: pasted lines go to the end (Q-10b).

        Decision C23 + P-3 + P-8: headered table (TSV/CSV, same columns as import, skipping or renumbering duplicate IDs)
        or one line per row ("speaker<TAB>line" or "speaker：line"; no speaker when neither)."""
        created = []
        with self.db.transaction() as conn:
            if conn.execute("SELECT 1 FROM projects WHERE id = ? AND deleted_at IS NULL", (project_id,)).fetchone() is None:
                raise AppError("not_found", status=404, params={"what": "project"})
            parsed = self._parse_paste(conn, project_id, text, renumber_duplicates=renumber_duplicates)
            if parsed["mode"] == "simple" and not parsed["items"]:
                raise AppError("validation_error", status=422, params={"fields": ["text"]})
            if review:
                versions = [tuple(r) for r in conn.execute(
                    "SELECT id,updated_at FROM lines WHERE project_id=? ORDER BY id", (project_id,))]
                preview = review.preview({"add": len(parsed["items"]), "skipped": parsed["skipped"], "text": text},
                                         [project_id, versions])
                if preview:
                    return preview
            existing_numbers = [
                int(r[0]) for r in conn.execute("SELECT source_id_text FROM lines WHERE project_id = ?", (project_id,))
                if str(r[0]).isdigit()
            ]
            reserved_numbers = [
                int(item["id_text"].strip()) for item in parsed["items"]
                if item["id_text"].strip().isdigit()
            ]
            next_num = max(existing_numbers + reserved_numbers, default=0) + 1
            # Q-10b: pasted lines always go to the end of the list in the pasted order; an "order"
            # column in the pasted table would otherwise slot them between existing lines.
            previous = None
            for item in parsed["items"]:
                values = dict(item["values"])
                values["order_value"] = self._order_after(conn, project_id, previous)
                values["order_text"] = ""
                if item["id_text"]:
                    source_id_text = item["id_text"]
                else:
                    source_id_text = str(next_num)
                    next_num += 1
                line = repo.create_line(
                    conn, project_id, source_id_text=source_id_text, passthrough_json=item["passthrough"],
                    origin="app", in_source=1, **values,
                )
                created.append(line["id"])
                previous = line["id"]
        return {
            "ids": created,
            "added": len(created),
            "skipped": parsed["skipped"],
            "renumbered": parsed["renumbered"],
            "mode": parsed["mode"],
        }

    def _order_after(self, conn: Any, project_id: str, after_id: str | None, *, distinct: bool = False) -> float:
        """An order value that puts a line right after ``after_id`` (the end when None) without
        changing the other lines (decision 25-10)."""
        values = [(r["id"], r["order_value"]) for r in conn.execute(
            "SELECT id, order_value FROM lines WHERE project_id = ? AND deleted_at IS NULL ORDER BY order_value, created_at, rowid", (project_id,))]
        if not values:
            return 10.0
        if after_id is None:
            return float(values[-1][1]) + 10.0
        index = next((i for i, (lid, _) in enumerate(values) if lid == after_id), None)
        if index is None:
            raise AppError("not_found", status=404, params={"what": "line"})
        current = float(values[index][1])
        if index == len(values) - 1:
            return current + 10.0
        following = float(values[index + 1][1])
        order = _between(current, following)
        if not distinct or current < order < following:
            return order
        # Equal imported orders, or two adjacent floats, leave no space to insert here.
        # Move only the immediately following lines needed to keep their existing order.
        order = math.nextafter(current, math.inf)
        previous = order
        for line_id, value in values[index + 1:]:
            if value > previous:
                break
            previous = math.nextafter(previous, math.inf)
            conn.execute("UPDATE lines SET order_value = ?, order_text = '', updated_at = ? WHERE id = ?",
                         (previous, _stamp(), line_id))
        return order

    def reorder(self, project_id: str, line_id: str, after_id: str | None) -> dict[str, Any]:
        """Move a line right after ``after_id`` (to the top when None)."""
        with self.db.transaction() as conn:
            line = self._line(conn, line_id)
            if line["project_id"] != project_id or after_id == line_id:
                raise AppError("validation_error", status=422, params={"fields": ["after_id"]})
            others = [(r["id"], float(r["order_value"])) for r in conn.execute(
                "SELECT id, order_value FROM lines WHERE project_id = ? AND deleted_at IS NULL AND id != ? ORDER BY order_value, created_at, rowid",
                (project_id, line_id))]
            if after_id is None:
                value = (others[0][1] - 10.0) if others else 10.0
            else:
                index = next((i for i, (lid, _) in enumerate(others) if lid == after_id), None)
                if index is None:
                    raise AppError("not_found", status=404, params={"what": "line"})
                value = others[index][1] + 10.0 if index == len(others) - 1 else _between(others[index][1], others[index + 1][1])
            conn.execute("UPDATE lines SET order_value = ?, order_text = ?, updated_at = ? WHERE id = ?",
                         (value, repr(value).removesuffix(".0"), _stamp(), line_id))
        return {"id": line_id, "order": value}

    def delete(self, line_id: str) -> None:
        """Remove from the app only; the source script keeps the row (decision 3-2d (6)). Takes stay on disk."""
        now = utc_now_iso()
        with self.db.transaction() as conn:
            self._line(conn, line_id)
            conn.execute("UPDATE lines SET deleted_at = ?, updated_at = ? WHERE id = ?", (now, _stamp(), line_id))

    def restore(self, line_id: str) -> None:
        with self.db.transaction() as conn:
            line = conn.execute(
                "SELECT l.deleted_at FROM lines l JOIN projects p ON p.id = l.project_id "
                "WHERE l.id = ? AND p.deleted_at IS NULL", (line_id,)).fetchone()
            if line is None:
                raise AppError("not_found", status=404, params={"what": "line"})
            if line["deleted_at"] is not None:
                conn.execute("UPDATE lines SET deleted_at = NULL, updated_at = ? WHERE id = ?", (_stamp(), line_id))

    def bulk(self, project_id: str, line_ids: list[str], action: str, values: dict[str, Any] | None = None) -> dict[str, Any]:
        if not line_ids or len(line_ids) > 5000:
            raise AppError("validation_error", status=422, params={"fields": ["line_ids"]})
        marks = ",".join("?" * len(line_ids))
        count = 0
        with self.db.transaction() as conn:
            found = [r["id"] for r in conn.execute(f"SELECT id FROM lines WHERE project_id = ? AND deleted_at IS NULL AND id IN ({marks})", (project_id, *line_ids))]
            if action in ("generate_on", "generate_off"):
                changes = {"generate": 1 if action == "generate_on" else 0}
            elif action == "set":
                clean = self._validate({k: v for k, v in (values or {}).items() if k in BULK_SET_FIELDS})
                if not clean:
                    raise AppError("validation_error", status=422, params={"fields": ["values"]})
                changes = clean
            elif action == "ack_stale":
                changes = None
            else:
                raise AppError("validation_error", status=422, params={"fields": ["action"]})
            for line_id in found:
                if changes is None:
                    count += 1 if self._ack(conn, line_id) else 0
                    continue
                sets = ", ".join(f"{k} = ?" for k in changes)
                conn.execute(f"UPDATE lines SET {sets}, updated_at = ? WHERE id = ?", (*changes.values(), _stamp(), line_id))
                count += 1
        return {"changed": count}

    @staticmethod
    def _comparison_parts(line, character, settings, spoken, plan, latest_variant):
        # Before adoption, compare the script under the model requested for this
        # variant. A PDD comparison does not change the app default or use CFG.
        kind = latest_variant["model"]["kind"] if latest_variant else settings["model_kind"]
        if kind != settings["model_kind"]:
            plan = resolve_voice(repo.line_input(line), character, model_kind=kind)
        return fingerprint_parts(spoken.text, plan, model=model_fingerprint({"model_kind": kind}),
                                 source_text=spoken.source)

    def _ack(self, conn: Any, line_id: str) -> bool:
        """"作り直さずに印を消す" (decision 9-5): remember the fingerprint of the current conditions."""
        settings = self.settings.get_all()
        line = self._line(conn, line_id)
        character = repo.find_character(conn, line["speaker"].strip(), self.paths.data_dir)
        plan = resolve_voice(repo.line_input(line), character, model_kind=settings["model_kind"])
        spoken = ProjectReading(conn, line["project_id"]).apply(line)
        take = conn.execute(
            "SELECT id, conditions_json FROM takes WHERE line_id=? AND file_deleted_at IS NULL "
            "ORDER BY (id = ?) DESC, take_no DESC LIMIT 1", (line_id, line["adopted_take_id"])
        ).fetchone()
        conditions = loads_json(take["conditions_json"], {}) if take else {}
        variant = _variant(conditions)
        parts = self._comparison_parts(line, character, settings, spoken, plan,
                                       conditions if variant and not line["adopted_take_id"] else None)
        fp = variant_ack(line, parts, take["id"]) if variant else combine(parts)
        conn.execute("UPDATE lines SET stale_ack_fingerprint = ?, updated_at = ? WHERE id = ?", (fp, _stamp(), line_id))
        return True

    # ------------------------------------------------------------------------------ takes
    def takes(self, line_id: str) -> list[dict[str, Any]]:
        with self.db.readonly() as conn:
            line = self._line(conn, line_id)
            rows = conn.execute("SELECT * FROM takes WHERE line_id = ? ORDER BY take_no DESC", (line_id,)).fetchall()
        out = []
        for r in rows:
            conditions = loads_json(r["conditions_json"], {})
            path = (self.paths.data_dir / r["file_rel_path"]).resolve()
            out.append({
                "id": r["id"], "take_no": r["take_no"], "duration": r["duration_sec"], "rating": r["rating"], "rejected": bool(r["rejected"]),
                "adopted": r["id"] == line["adopted_take_id"], "seed": r["seed"], "base_seed": r["base_seed"], "candidate_index": r["candidate_index"],
                "created_at": r["created_at"], "file_deleted": bool(r["file_deleted_at"]), "path": str(path),
                "location": r["location"], "gpu_name": r["gpu_name"],
                "conditions": {
                    "model": (conditions.get("model") or {}).get("kind"), "text": (conditions.get("request") or {}).get("text"),
                    "style_caption": (conditions.get("request") or {}).get("style_caption"),
                    "voice_caption": (conditions.get("request") or {}).get("voice_caption"),
                    "voice": conditions.get("voice"), "speed": conditions.get("speed"), "warnings": conditions.get("warnings"),
                    "irodori_commit": conditions.get("irodori_commit"), "messages": conditions.get("messages"),
                    "cfg": {k: v for k, v in (conditions.get("request") or {}).items() if k.startswith("cfg_scale_")},
                    "line_detail": conditions.get("line_detail"),
                },
            })
        return out

    def patch_take(self, take_id: str, changes: dict[str, Any], *, review: Review | None = None) -> dict | None:
        sets, values = [], []
        if "rating" in changes:
            rating = changes["rating"]
            if rating is not None and (not isinstance(rating, int) or isinstance(rating, bool) or not 1 <= rating <= 5):
                raise AppError("validation_error", status=422, params={"fields": ["rating"]})
            sets.append("rating = ?")
            values.append(rating)
        if "rejected" in changes:
            if not isinstance(changes["rejected"], bool):
                raise AppError("validation_error", status=422, params={"fields": ["rejected"]})
            sets.append("rejected = ?")
            values.append(int(changes["rejected"]))
        if not sets:
            return
        with self.db.transaction() as conn:
            row = conn.execute("SELECT line_id FROM takes WHERE id = ?", (take_id,)).fetchone()
            if row is None:
                raise AppError("not_found", status=404, params={"what": "take"})
            if review:
                current = conn.execute("SELECT t.rejected,l.adopted_take_id,l.updated_at FROM takes t "
                                       "JOIN lines l ON t.line_id=l.id WHERE t.id=? AND l.deleted_at IS NULL "
                                       "AND t.file_deleted_at IS NULL", (take_id,)).fetchone()
                if current is None:
                    raise AppError("not_found", status=404)
                preview = review.preview({"take_id": take_id, "before": bool(current[0]), "after": changes["rejected"],
                                          "clears_adoption": current[1] == take_id and changes["rejected"]}, list(current))
                if preview:
                    return preview
            conn.execute(f"UPDATE takes SET {', '.join(sets)} WHERE id = ?", (*values, take_id))
            if changes.get("rejected"):  # a rejected take cannot stay adopted
                conn.execute("UPDATE lines SET adopted_take_id = NULL, updated_at = ? WHERE id = ? AND adopted_take_id = ?", (_stamp(), row["line_id"], take_id))

    def adopt(self, line_id: str, take_id: str | None) -> None:
        with self.db.transaction() as conn:
            self._line(conn, line_id)
            if take_id is not None:
                take = conn.execute("SELECT rejected, file_deleted_at FROM takes WHERE id = ? AND line_id = ?", (take_id, line_id)).fetchone()
                if take is None:
                    raise AppError("not_found", status=404, params={"what": "take"})
                if take["rejected"] or take["file_deleted_at"]:
                    raise AppError("take_not_adoptable", status=409)
            conn.execute("UPDATE lines SET adopted_take_id = ?, updated_at = ? WHERE id = ?", (take_id, _stamp(), line_id))

    def delete_rejected(self, line_id: str) -> dict[str, Any]:
        """Decision 7-8: only by the user's action. The files are removed; the records stay."""
        removed = 0
        with self.db.transaction() as conn:
            self._line(conn, line_id)
            rows = conn.execute("SELECT id, file_rel_path FROM takes WHERE line_id = ? AND rejected = 1 AND file_deleted_at IS NULL", (line_id,)).fetchall()
            now = utc_now_iso()
            for row in rows:
                path = (self.paths.data_dir / row["file_rel_path"]).resolve()
                if not is_within(path, self.paths.data_dir):
                    continue
                path.unlink(missing_ok=True)
                conn.execute("UPDATE takes SET file_deleted_at = ? WHERE id = ?", (now, row["id"]))
                removed += 1
        return {"removed": removed}

    def open_take_folder(self, take_id: str) -> None:
        with self.db.readonly() as conn:
            row = conn.execute("SELECT file_rel_path FROM takes WHERE id = ?", (take_id,)).fetchone()
        if row is None:
            raise AppError("not_found", status=404, params={"what": "take"})
        path = (self.paths.data_dir / row["file_rel_path"]).resolve()
        if not is_within(path, self.paths.data_dir) or not path.exists():
            raise AppError("not_found", status=404, params={"what": "take_file"})
        _show_in_explorer(path)

    # ------------------------------------------------------------------------ send preview
    def send_preview(self, line_id: str) -> dict[str, Any]:
        """What would be sent to v5 for this line (D09)."""
        settings = self.settings.get_all()
        with self.db.readonly() as conn:
            line = self._line(conn, line_id)
            spoken = ProjectReading(conn, line["project_id"]).apply(line)
            character = repo.find_character(conn, line["speaker"], self.paths.data_dir)
        plan = resolve_voice(repo.line_input(line), character, model_kind=settings["model_kind"])
        return {
            "text": spoken.text, "model": model_label(settings["model_kind"]), "voice_mode": plan.mode,
            "ref_set": plan.ref_set_name, "voice_caption": plan.voice_caption, "style_caption": plan.style_caption, "speed": plan.speed,
            "cfg": plan.cfg, "warnings": plan.warnings, "error": plan.error, "error_params": plan.error_params,
            "dictionaries_applied": len(spoken.applied),
        }


def _stamp() -> str:
    # Microseconds: two edits in the same millisecond must still give the import and write-back
    # previews something different to compare (D-31).
    return datetime.now(UTC).isoformat(timespec="microseconds")


def _between(a: float, b: float) -> float:
    value = (a + b) / 2.0
    for digits in (0, 1, 2, 3, 4, 5, 6):
        rounded = round(value, digits)
        if a < rounded < b:
            return rounded
    return value


def _show_in_explorer(path: Path) -> None:
    if os.name != "nt":
        raise AppError("unsupported_platform", status=501)
    subprocess.Popen(["explorer.exe", f"/select,{path}"], shell=False)  # noqa: S603, S607 - fixed program, argument list
