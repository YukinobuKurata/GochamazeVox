"""Import from and write back to the source script (docs/SYNC_DESIGN.md).

Two steps each: a preview (screens C and D) that changes nothing, and an apply that uses the
preview. A preview is refused at apply time when the app changed in between (SYNC_DESIGN 3-1
step 8); a write-back preview is also refused when the cells it writes changed in the source.
"""
from __future__ import annotations

import hashlib
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.config import AppPaths
from app.core.errors import AppError
from app.db.database import Database, dumps_json, new_id, utc_now_iso
from app.services import repo
from app.services.settings_service import SettingsService
from app.sources import csv_source, google_source, ods_source, xlsx_source
from app.sources.csv_source import SourceReadError
from app.sources.plan import AppendRow, CellWrite, WritePlan
from app.sources.table import SheetTable
from app.sync import checks
from app.sync.checks import CharacterInfo, ParsedSource
from app.sync.columns import EDITABLE, RESULTS, HeaderMap, map_header
from app.sync.diff import (
    ImportDiff,
    WritebackDiff,
    import_diff,
    reorder_moves,
    template_row,
    writeback_diff,
)
from app.sync.values import cell_value, clean_text, line_fields, number_text, parse_number

log = logging.getLogger(__name__)

KINDS = ("google", "xlsx", "ods", "csv")
SUFFIXES = {"xlsx": (".xlsx", ".xlsm"), "ods": (".ods",), "csv": (".csv",)}
PREVIEW_TTL = 3600.0


@dataclass
class _Preview:
    kind: str  # import / writeback
    project_id: str
    app_hash: str
    created: float
    table: SheetTable
    header: HeaderMap
    parsed: ParsedSource
    diff: Any
    extra: dict[str, Any] = field(default_factory=dict)


def _error(exc: SourceReadError) -> AppError:
    status = 409 if exc.code in ("source_open_in_excel", "source_locked", "source_changed", "app_changed") else 400
    return AppError(exc.code, status=status, params=exc.params)


class SyncService:
    def __init__(
        self,
        db: Database,
        paths: AppPaths,
        settings: SettingsService,
        google_api: Callable[[], google_source.GoogleSheets] | None = None,
    ) -> None:
        self.db = db
        self.paths = paths
        self.settings = settings
        self.google_auth = google_source.GoogleAuth(paths.secrets_dir)
        self._google_api = google_api
        self._previews: dict[str, _Preview] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------------- sources
    def google(self) -> google_source.GoogleSheets:
        if self._google_api is not None:
            return self._google_api()
        return google_source.GoogleSheets(lambda write: self.google_auth.access_token(write=write))

    def inspect(self, kind: str, locator: str) -> dict[str, Any]:
        """The tabs to choose from (decision 27-1). CSV has none."""
        try:
            if kind == "google":
                spreadsheet_id, gid = google_source.parse_spreadsheet(locator)
                tabs = self.google().tabs(spreadsheet_id)
                return {"tabs": tabs, "selected_tab_id": str(gid) if gid is not None else None}
            path = self._file(kind, locator)
            if kind == "xlsx":
                return {"tabs": [{"name": n, "id": None} for n in xlsx_source.sheet_names(path)]}
            if kind == "ods":
                return {"tabs": [{"name": n, "id": None} for n in ods_source.sheet_names(path)]}
            return {"tabs": []}
        except PermissionError as exc:
            raise AppError("source_locked", status=409, params={"path": locator}) from exc
        except SourceReadError as exc:
            raise _error(exc) from exc

    def _file(self, kind: str, locator: str) -> Path:
        if kind not in SUFFIXES:
            raise AppError("validation_error", status=422, params={"fields": ["kind"]})
        path = Path(locator)
        if not path.is_absolute() or not path.is_file():
            raise AppError("source_not_found", status=404, params={"path": locator})
        if path.suffix.lower() not in SUFFIXES[kind]:
            raise AppError("source_kind_mismatch", status=422, params={"suffix": path.suffix})
        return path

    def _resolve_source(self, kind: str, locator: str, tab_name: str = "", id_prefix: str = "") -> dict[str, Any]:
        if kind not in KINDS:
            raise AppError("validation_error", status=422, params={"fields": ["kind"]})
        tab_id = None
        if kind == "google":
            spreadsheet_id, _ = google_source.parse_spreadsheet(locator)
            tabs = self.inspect(kind, locator)["tabs"]
            match = next((t for t in tabs if t["name"] == tab_name), None)
            if match is None:
                raise AppError("sheet_not_found", status=400, params={"sheet": tab_name})
            locator, tab_id = spreadsheet_id, match["id"]
        else:
            path = self._file(kind, locator)
            locator = str(path)
            if kind in ("xlsx", "ods") and tab_name not in [t["name"] for t in self.inspect(kind, locator)["tabs"]]:
                raise AppError("sheet_not_found", status=400, params={"sheet": tab_name})
        display = Path(locator).name if kind != "google" else locator
        if tab_name:
            display = f"{display} / {tab_name}"
        return {
            "kind": kind,
            "locator": locator,
            "tab_name": tab_name,
            "tab_id": tab_id,
            "display_name": display,
            "id_prefix": id_prefix,
            "last_imported_at": None,
        }

    def connect(self, project_id: str, kind: str, locator: str, tab_name: str = "", id_prefix: str = "") -> dict[str, Any]:
        resolved = self._resolve_source(kind, locator, tab_name, id_prefix)
        with self.db.transaction() as conn:
            self._project(conn, project_id)
            existing = conn.execute("SELECT id FROM sources WHERE project_id = ?", (project_id,)).fetchone()
            if existing:
                # Switching keeps the baselines: lines are matched by ID (decision 5-6, SYNC_DESIGN 3-3).
                conn.execute(
                    "UPDATE sources SET kind = ?, locator = ?, tab_name = ?, tab_id = ?, display_name = ?, id_prefix = ? "
                    "WHERE project_id = ?",
                    (resolved["kind"], resolved["locator"], resolved["tab_name"], resolved["tab_id"],
                     resolved["display_name"], resolved["id_prefix"], project_id))
            else:
                conn.execute(
                    "INSERT INTO sources (id, project_id, kind, locator, tab_name, tab_id, display_name, id_prefix, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (new_id(), project_id, resolved["kind"], resolved["locator"], resolved["tab_name"],
                     resolved["tab_id"], resolved["display_name"], resolved["id_prefix"], utc_now_iso()))
        return self.source(project_id) or {}

    def disconnect(self, project_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM sources WHERE project_id = ?", (project_id,))

    def source(self, project_id: str) -> dict[str, Any] | None:
        with self.db.readonly() as conn:
            row = conn.execute("SELECT * FROM sources WHERE project_id = ?", (project_id,)).fetchone()
        if row is None:
            return None
        data = dict(row)
        data["can_write"], data["write_blocker"] = self._write_capability(data)
        return data

    def _write_capability(self, source: dict[str, Any]) -> tuple[bool, str | None]:
        if not self.settings.get_all()["writeback_enabled"]:
            return False, "writeback_disabled"
        if source["kind"] == "ods":
            return False, "ods_read_only"  # decision 27-4
        if source["kind"] == "xlsx" and source["locator"].lower().endswith(".xlsm"):
            return False, "xlsm_read_only"
        return True, None

    def _project(self, conn: Any, project_id: str) -> dict[str, Any]:
        row = conn.execute("SELECT * FROM projects WHERE id = ? AND deleted_at IS NULL", (project_id,)).fetchone()
        if row is None:
            raise AppError("not_found", status=404, params={"what": "project"})
        return dict(row)

    def _read(self, source: dict[str, Any]) -> SheetTable:
        kind, locator = source["kind"], source["locator"]
        try:
            if kind == "csv":
                return csv_source.read(Path(locator))
            if kind == "xlsx":
                return xlsx_source.read(Path(locator), source["tab_name"])
            if kind == "ods":
                return ods_source.read(Path(locator), source["tab_name"])
            return google_source.read(self.google(), locator, source["tab_name"])
        except FileNotFoundError as exc:
            raise AppError("source_not_found", status=404, params={"path": locator}) from exc
        except PermissionError as exc:
            raise AppError("source_locked", status=409, params={"path": str(source["locator"])}) from exc
        except SourceReadError as exc:
            raise _error(exc) from exc

    # ----------------------------------------------------------------------------- state
    def _app_state(self, conn: Any, project_id: str) -> tuple[list[dict[str, Any]], dict[str, dict[str, str]], str]:
        lines = [dict(r) for r in conn.execute("SELECT * FROM lines WHERE project_id = ? ORDER BY order_value, created_at", (project_id,))]
        baselines: dict[str, dict[str, str]] = {}
        digest = hashlib.sha256()
        for line in lines:
            digest.update(f"{line['id']}|{line['updated_at']}|{line['deleted_at']}|{line['in_source']}|{line['adopted_take_id']};".encode())
        for row in conn.execute(
            "SELECT b.line_id, b.column_key, b.value FROM line_baseline b JOIN lines l ON l.id = b.line_id "
            "WHERE l.project_id = ? ORDER BY b.line_id, b.column_key", (project_id,)):
            baselines.setdefault(row["line_id"], {})[row["column_key"]] = row["value"]
            digest.update(f"{row['line_id']}|{row['column_key']}|{row['value']};".encode())
        return lines, baselines, digest.hexdigest()

    def _characters(self, conn: Any) -> dict[str, CharacterInfo]:
        result: dict[str, CharacterInfo] = {}
        for row in conn.execute("SELECT id, display_name, voice_mode FROM characters WHERE deleted_at IS NULL"):
            sets = frozenset(r[0] for r in conn.execute("SELECT name FROM ref_sets WHERE character_id = ?", (row["id"],)))
            result[row["display_name"].strip()] = CharacterInfo(
                row["display_name"], row["voice_mode"] != "none", sets, row["voice_mode"] == "reference")
        return result

    def _store(self, preview: _Preview) -> str:
        with self._lock:
            now = time.monotonic()
            for key in [k for k, p in self._previews.items() if now - p.created > PREVIEW_TTL]:
                del self._previews[key]
            preview_id = new_id()
            self._previews[preview_id] = preview
        return preview_id

    def _take(self, preview_id: str, kind: str, project_id: str) -> _Preview:
        with self._lock:
            preview = self._previews.get(preview_id)
        if preview is None or preview.kind != kind or preview.project_id != project_id:
            raise AppError("preview_expired", status=409)
        return preview

    def _need_source(self, conn: Any, project_id: str) -> dict[str, Any]:
        self._project(conn, project_id)
        row = conn.execute("SELECT * FROM sources WHERE project_id = ?", (project_id,)).fetchone()
        if row is None:
            raise AppError("source_not_connected", status=400)
        return dict(row)

    # ----------------------------------------------------------------------------- import
    def import_preview(self, project_id: str) -> dict[str, Any]:
        with self.db.readonly() as conn:
            source = self._need_source(conn, project_id)
        table = self._read(source)
        header = map_header(table.header)
        if header.missing_required or header.duplicates:
            raise AppError("columns_invalid", status=400, params={
                "missing": header.missing_required, "duplicates": header.duplicates, "header": table.header})
        parsed = checks.parse(table, header, source["id_prefix"])
        with self.db.readonly() as conn:
            lines, baselines, app_hash = self._app_state(conn, project_id)
            characters = self._characters(conn)
            next_app_id = max([int(l["source_id_text"]) for l in lines if l["source_id_text"].isdigit()], default=0) + 1
        diff = import_diff(parsed, header, lines, baselines)
        issues = parsed.issues + diff.issues + checks.check_characters(parsed.lines, characters)
        preview_id = self._store(_Preview("import", project_id, app_hash, time.monotonic(), table, header, parsed, diff))
        return {
            "preview_id": preview_id,
            "source": {k: source[k] for k in ("kind", "display_name", "tab_name", "last_imported_at")},
            "columns": {
                "known": [table.header[i] for _, i in sorted(header.known.items(), key=lambda kv: kv[1])],
                "passthrough": [name for _, name in header.passthrough],
            },
            "new": [{"id": s.id_text, "row": s.row_number, "speaker": s.values.get("speaker", ""), "text": s.values.get("text", ""),
                     "order": s.values.get("order", "")} for s in diff.new],
            "changes": diff.changes,
            "passthrough_only": [p for p in diff.passthrough if p["line_id"] not in {c["line_id"] for c in diff.changes}],
            "gone": self._with_take_counts(diff.gone),
            "restored": diff.restored,
            "conflicts": diff.conflicts,
            "issues": [i.as_dict() for i in issues],
            "next_id": max(parsed.next_id, next_app_id),
        }

    def _with_take_counts(self, gone: list[dict[str, Any]]) -> list[dict[str, Any]]:
        with self.db.readonly() as conn:
            for item in gone:
                item["takes"] = conn.execute("SELECT COUNT(*) FROM takes WHERE line_id = ? AND file_deleted_at IS NULL", (item["line_id"],)).fetchone()[0]
        return gone

    def import_apply(self, project_id: str, preview_id: str, choices: dict[str, str]) -> dict[str, Any]:
        preview = self._take(preview_id, "import", project_id)
        diff: ImportDiff = preview.diff
        now = utc_now_iso()
        with self.db.transaction() as conn:
            _, _, app_hash = self._app_state(conn, project_id)
            if app_hash != preview.app_hash:
                raise AppError("app_changed", status=409)
            invalid = {(i.row_number, i.params.get("column")) for i in preview.parsed.issues if i.code == "number_invalid"}
            for source in diff.new:
                self._insert_line(conn, project_id, source, now, invalid)
            for change in diff.changes:
                source = diff.matched[change["line_id"]]
                for column in change["columns"]:
                    self._take_source_value(conn, change["line_id"], column["key"], source, now, invalid)
            for conflict in diff.conflicts:
                source = diff.matched[conflict["line_id"]]
                if choices.get(conflict["conflict_id"], "source") == "source":
                    self._take_source_value(conn, conflict["line_id"], conflict["key"], source, now, invalid)
                else:  # keep the app's value; the next write-back writes it
                    self._baseline(conn, conflict["line_id"], conflict["key"], clean_text(source.values.get(conflict["key"], "")))
            for line_id, key, text in diff.settle:
                self._baseline(conn, line_id, key, text)
            for line_id, source in diff.matched.items():
                conn.execute("UPDATE lines SET passthrough_json = ?, sheet_row_hint = ?, in_source = 1 WHERE id = ?",
                             (dumps_json(source.passthrough), source.row_number, line_id))
                for key in ("id", *RESULTS):
                    if key == "id":
                        self._baseline(conn, line_id, "id", source.id_text)
                    elif key in preview.header.known:
                        self._baseline(conn, line_id, key, clean_text(source.values.get(key, "")))
            for gone in diff.gone:
                conn.execute("UPDATE lines SET in_source = 0, updated_at = ? WHERE id = ?", (now, gone["line_id"]))
            conn.execute("UPDATE sources SET header_json = ?, last_imported_at = ? WHERE project_id = ?",
                         (dumps_json(preview.table.header), now, project_id))
        with self._lock:
            self._previews.pop(preview_id, None)
        return {"added": len(diff.new), "changed": len(diff.changes), "conflicts": len(diff.conflicts),
                "gone": len(diff.gone), "restored": len(diff.restored)}

    def import_preview_new(self, kind: str, locator: str, tab_name: str = "", id_prefix: str = "") -> dict[str, Any]:
        """Preview a source script before creating a project (P-1: cancelling leaves no empty project)."""
        source = self._resolve_source(kind, locator, tab_name, id_prefix)
        table = self._read(source)
        header = map_header(table.header)
        if header.missing_required or header.duplicates:
            raise AppError("columns_invalid", status=400, params={
                "missing": header.missing_required, "duplicates": header.duplicates, "header": table.header})
        parsed = checks.parse(table, header, source["id_prefix"])
        with self.db.readonly() as conn:
            characters = self._characters(conn)
        diff = import_diff(parsed, header, [], {})
        issues = parsed.issues + diff.issues + checks.check_characters(parsed.lines, characters)
        preview_id = self._store(_Preview("new_project", "", "", time.monotonic(), table, header, parsed, diff, {"source": source}))
        return {
            "preview_id": preview_id,
            "source": {k: source[k] for k in ("kind", "display_name", "tab_name", "last_imported_at")},
            "columns": {
                "known": [table.header[i] for _, i in sorted(header.known.items(), key=lambda kv: kv[1])],
                "passthrough": [name for _, name in header.passthrough],
            },
            "new": [{"id": s.id_text, "row": s.row_number, "speaker": s.values.get("speaker", ""), "text": s.values.get("text", ""),
                     "order": s.values.get("order", "")} for s in diff.new],
            "changes": [],
            "passthrough_only": [],
            "gone": [],
            "restored": [],
            "conflicts": [],
            "issues": [i.as_dict() for i in issues],
            "next_id": max(parsed.next_id, 1),
        }

    def create_project_from_preview(self, name: str, preview_id: str) -> dict[str, Any]:
        """Create the project, connect the source and import the previewed lines in one transaction (P-1)."""
        clean_name = name.strip()
        if not clean_name:
            raise AppError("validation_error", status=422, params={"fields": ["name"]})
        preview = self._take(preview_id, "new_project", "")
        diff: ImportDiff = preview.diff
        source = preview.extra["source"]
        now = utc_now_iso()
        with self.db.transaction() as conn:
            project = repo.create_project(conn, clean_name)
            project_id = project["id"]
            conn.execute(
                "INSERT INTO sources (id, project_id, kind, locator, tab_name, tab_id, display_name, id_prefix, header_json, last_imported_at, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (new_id(), project_id, source["kind"], source["locator"], source["tab_name"], source["tab_id"],
                 source["display_name"], source["id_prefix"], dumps_json(preview.table.header), now, now))
            invalid = {(i.row_number, i.params.get("column")) for i in preview.parsed.issues if i.code == "number_invalid"}
            for source_line in diff.new:
                self._insert_line(conn, project_id, source_line, now, invalid)
        with self._lock:
            self._previews.pop(preview_id, None)
        return {"project": project, "added": len(diff.new), "changed": 0, "conflicts": 0, "gone": 0, "restored": 0}

    def _baseline(self, conn: Any, line_id: str, key: str, value: str) -> None:
        conn.execute("INSERT INTO line_baseline (line_id, column_key, value) VALUES (?, ?, ?) "
                     "ON CONFLICT(line_id, column_key) DO UPDATE SET value = excluded.value", (line_id, key, value))

    def _line_fields(self, key: str, text: str) -> dict[str, Any] | None:
        return line_fields(key, text)

    def _take_source_value(self, conn: Any, line_id: str, key: str, source: checks.SourceLine, now: str,
                           invalid: set[tuple[int, str | None]]) -> None:
        text = source.values.get(key, "")
        fields = None if (source.row_number, key) in invalid else self._line_fields(key, text)
        if fields is None:
            return
        sets = ", ".join(f"{k} = ?" for k in fields)
        conn.execute(f"UPDATE lines SET {sets}, updated_at = ? WHERE id = ?", (*fields.values(), now, line_id))
        self._baseline(conn, line_id, key, clean_text(text))

    def _insert_line(self, conn: Any, project_id: str, source: checks.SourceLine, now: str,
                     invalid: set[tuple[int, str | None]]) -> None:
        values: dict[str, Any] = {}
        for key in EDITABLE:
            if key in source.values and (source.row_number, key) not in invalid:
                values.update(self._line_fields(key, source.values[key]) or {})
        if "order_value" not in values:
            last = conn.execute("SELECT COALESCE(MAX(order_value), 0) FROM lines WHERE project_id = ?", (project_id,)).fetchone()[0]
            values.update({"order_value": float(last) + 10, "order_text": ""})
        row = repo.create_line(
            conn, project_id, source_id_text=source.id_text, passthrough_json=source.passthrough,
            origin="source", in_source=1, sheet_row_hint=source.row_number, **values)
        prefix = source.key[: len(source.key) - len(repo.match_key(source.id_text))]
        if prefix:
            conn.execute("UPDATE lines SET match_key = ? WHERE id = ?", (source.key, row["id"]))
        self._baseline(conn, row["id"], "id", source.id_text)
        for key, text in source.values.items():
            self._baseline(conn, row["id"], key, clean_text(text))

    # -------------------------------------------------------------------------- write-back
    def _results(self, conn: Any, lines: list[dict[str, Any]]) -> dict[str, dict[str, str]]:
        """Result columns (decisions 3-2f to 3-2j)."""
        results: dict[str, dict[str, str]] = {}
        for line in lines:
            values = {"result_adopted": "", "result_exported": "", "result_duration": ""}
            take = None
            if line["adopted_take_id"]:
                take = conn.execute("SELECT * FROM takes WHERE id = ? AND file_deleted_at IS NULL", (line["adopted_take_id"],)).fetchone()
            if take is not None:
                values["result_adopted"] = str((self.paths.data_dir / take["file_rel_path"]).resolve())
                values["result_duration"] = f"{take['duration_sec']:.2f}"
                export = conn.execute(
                    "SELECT i.take_id, i.file_path FROM export_items i JOIN exports e ON e.id = i.export_id "
                    "WHERE i.line_id = ? ORDER BY e.created_at DESC LIMIT 1", (line["id"],)).fetchone()
                if export and export["take_id"] == take["id"] and Path(export["file_path"]).is_file():
                    values["result_exported"] = export["file_path"]
            results[line["id"]] = values
        return results

    def writeback_preview(self, project_id: str, *, reorder_rows: bool = True) -> dict[str, Any]:
        with self.db.readonly() as conn:
            source = self._need_source(conn, project_id)
            project = self._project(conn, project_id)
        can_write, blocker = self._write_capability(source)
        if not can_write:
            raise AppError("writeback_unavailable", status=400, params={"reason": blocker})
        table = self._read(source)
        header = map_header(table.header)
        if header.missing_required or header.duplicates:
            raise AppError("columns_invalid", status=400, params={"missing": header.missing_required, "duplicates": header.duplicates})
        parsed = checks.parse(table, header, source["id_prefix"])
        with self.db.readonly() as conn:
            lines, baselines, app_hash = self._app_state(conn, project_id)
            results = self._results(conn, lines)
        width = max(len(table.header), max((len(r.cells) for r in table.rows), default=0))
        diff = writeback_diff(parsed, header, width, lines, baselines, results)
        last_row = 1 + len(table.rows)
        warnings: list[str] = []
        reorder: dict[str, Any] = {"available": source["kind"] == "google", "requested": bool(reorder_rows), "moves": [], "blocked_by": []}
        if source["kind"] == "xlsx":
            if table.meta.get("has_drawings"):
                warnings.append("xlsx_drawings_may_be_lost")  # decision 27-3
            if xlsx_source.is_open_elsewhere(Path(source["locator"])):
                warnings.append("source_open_in_excel")
            reorder["guide"] = "excel_sort_by_order"  # decision 27-6
        if source["kind"] == "google" and reorder_rows:
            reorder.update(self._google_reorder(source, parsed, lines, diff, last_row))
        preview = _Preview("writeback", project_id, app_hash, time.monotonic(), table, header, parsed, diff,
                           {"last_row": last_row, "reorder": reorder, "source": source, "project": project})
        preview_id = self._store(preview)
        backup = None
        if source["kind"] in ("xlsx", "csv"):
            backup = str(self.paths.projects_dir / project["folder_name"] / "source-backups")
        return {
            "preview_id": preview_id,
            "source": {k: source[k] for k in ("kind", "display_name", "tab_name", "last_written_at")},
            "writes": [w for w in diff.writes if w["kind"] == "edit"],
            "result_writes": [w for w in diff.writes if w["kind"] == "result"],
            "conflicts": diff.conflicts,
            "source_changed": len(diff.source_changed),
            "unwritable": diff.unwritable,
            "new_columns": [name for _, _, name in diff.new_headers],
            "appended": [{k: a[k] for k in ("line_id", "id", "speaker", "text")} for a in diff.appended],
            "reorder": reorder,
            "backup_folder": backup,
            "warnings": warnings,
            "nothing_to_write": not (diff.writes or diff.conflicts or diff.appended or diff.new_headers or reorder["moves"]),
        }

    def _google_reorder(self, source: dict[str, Any], parsed: ParsedSource, lines: list[dict[str, Any]],
                        diff: WritebackDiff, last_row: int) -> dict[str, Any]:
        by_key = {l["match_key"]: l for l in lines}
        order_of: dict[str, float] = {}
        for s in parsed.lines:
            line = by_key.get(s.key)
            number = float(line["order_value"]) if line and not line["deleted_at"] else parse_number(s.values.get("order"))
            order_of[s.key] = number if number is not None else float("inf")
        row_order = list(parsed.row_order)
        by_id = {l["id"]: l for l in lines}
        for offset, append in enumerate(diff.appended):
            key = by_id[append["line_id"]]["match_key"]
            row_order.append((last_row + 1 + offset, key))
            order_of[key] = append["order"]
        moves, moved = reorder_moves(row_order, order_of)
        result: dict[str, Any] = {"moves": [[m.start, m.end, m.destination] for m in moves],
                                  "moved_ids": [next((l["source_id_text"] for l in lines if l["match_key"] == k), k) for k in moved]}
        if moves:
            api = self.google()
            sheet = api.sheet(source["locator"], source["tab_name"])
            first = next((r for r, k in parsed.row_order if k is not None), 2) - 1
            result["blocked_by"] = google_source.reorder_blockers(sheet, first, api.hidden_rows(source["locator"], source["tab_name"]))
        return result

    def writeback_apply(self, project_id: str, preview_id: str, choices: dict[str, str], *, reorder_rows: bool = True) -> dict[str, Any]:
        preview = self._take(preview_id, "writeback", project_id)
        diff: WritebackDiff = preview.diff
        source, project = preview.extra["source"], preview.extra["project"]
        with self.db.readonly() as conn:
            lines, _, app_hash = self._app_state(conn, project_id)
        if app_hash != preview.app_hash:
            raise AppError("app_changed", status=409)
        # The cells we write must still hold what the preview saw (no lost edits in the source).
        current = self._read(source)
        if current.header != preview.table.header or [ (r.row_number, r.cells) for r in current.rows] != \
                [(r.row_number, r.cells) for r in preview.table.rows]:
            raise AppError("source_changed", status=409)
        plan = WritePlan()
        written: list[tuple[str, str, str]] = []  # (line id, key, text) -> baseline after success
        take_source: list[dict[str, Any]] = []
        for write in diff.writes:
            plan.cells.append(CellWrite(write["row"], write["column"], cell_value(write["key"], write["value"])))
            written.append((write["line_id"], write["key"], write["value"]))
        for conflict in diff.conflicts:
            if choices.get(conflict["conflict_id"], "app") == "app":
                plan.cells.append(CellWrite(conflict["row"], conflict["column"], cell_value(conflict["key"], conflict["app"])))
                written.append((conflict["line_id"], conflict["key"], conflict["app"]))
            else:
                take_source.append(conflict)
        plan.new_headers = [(index, name) for index, _, name in diff.new_headers]
        for append in diff.appended:
            plan.appended.append(AppendRow(append["line_id"], append["values"], template_row(append["order"], preview.parsed, lines)))
        moves = preview.extra["reorder"].get("moves", []) if reorder_rows and not preview.extra["reorder"].get("blocked_by") else []
        backup_path = None
        try:
            if source["kind"] == "csv":
                backup_path, rows = self._write_csv(Path(source["locator"]), project, plan)
            elif source["kind"] == "xlsx":
                folder = self.paths.projects_dir / project["folder_name"] / "source-backups"
                if xlsx_source.is_open_elsewhere(Path(source["locator"])):
                    raise SourceReadError("source_open_in_excel")
                backup_path = str(xlsx_source.backup(Path(source["locator"]), folder))
                rows = xlsx_source.write(Path(source["locator"]), source["tab_name"], plan)
            elif source["kind"] == "google":
                rows = google_source.write(self.google(), source["locator"], source["tab_name"], plan,
                                           preview.extra["last_row"], [tuple(m) for m in moves])
            else:
                raise SourceReadError("writeback_unavailable")
        except PermissionError as exc:
            raise AppError("source_locked", status=409, params={"path": str(source["locator"])}) from exc
        except SourceReadError as exc:
            raise _error(exc) from exc
        now = utc_now_iso()
        with self.db.transaction() as conn:
            for line_id, key, text in written:
                self._baseline(conn, line_id, key, text)
            for conflict in take_source:
                fields = self._line_fields(conflict["key"], conflict["source"])
                if fields:
                    sets = ", ".join(f"{k} = ?" for k in fields)
                    conn.execute(f"UPDATE lines SET {sets}, updated_at = ? WHERE id = ?", (*fields.values(), now, conflict["line_id"]))
                self._baseline(conn, conflict["line_id"], conflict["key"], conflict["source"])
            for append in diff.appended:
                for key, text in append["texts"].items():
                    self._baseline(conn, append["line_id"], key, text)
                conn.execute("UPDATE lines SET sheet_row_hint = ?, in_source = 1 WHERE id = ?", (rows.get(append["line_id"]), append["line_id"]))
            header = list(preview.table.header) + [""] * max(0, max((i for i, _ in plan.new_headers), default=-1) + 1 - len(preview.table.header))
            for index, name in plan.new_headers:
                header[index] = name
            conn.execute("UPDATE sources SET header_json = ?, last_written_at = ? WHERE project_id = ?", (dumps_json(header), now, project_id))
        with self._lock:
            self._previews.pop(preview_id, None)
        return {"written_cells": len(plan.cells), "new_columns": len(plan.new_headers), "appended": len(plan.appended),
                "moved_rows": len(moves), "backup": backup_path}

    def _write_csv(self, path: Path, project: dict[str, Any], plan: WritePlan) -> tuple[str, dict[str, int]]:
        rows, encoding, newline = csv_source.read_raw(path)
        folder = self.paths.projects_dir / project["folder_name"] / "source-backups"
        backup = csv_source.next_backup_path(folder, path)
        try:
            backup.write_bytes(path.read_bytes())
        except PermissionError as exc:
            raise SourceReadError("source_locked", path=str(path)) from exc

        def put(r: int, c: int, value: Any) -> None:
            while len(rows) < r:
                rows.append([])
            row = rows[r - 1]
            while len(row) <= c:
                row.append("")
            row[c] = _csv_text(value)

        for index, name in plan.new_headers:
            put(1, index, name)
        for write in plan.cells:
            put(write.row_number, write.column, write.value)
        while plan.appended and rows and not any(v.strip() for v in rows[-1]):
            rows.pop()  # new rows go right after the last row with content
        appended: dict[str, int] = {}
        for append in plan.appended:
            rows.append([])
            for column, value in append.values.items():
                put(len(rows), column, value)
            appended[append.line_id] = len(rows)
        csv_source.write(path, rows, encoding, newline)
        return str(backup), appended


def _csv_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float | int) and not isinstance(value, bool):
        return number_text(value)
    return str(value)


__all__ = ["SyncService"]
