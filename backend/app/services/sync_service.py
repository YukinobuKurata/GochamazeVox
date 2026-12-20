"""Import from and write back to the source script (docs/SYNC_DESIGN.md).

Two steps each: a preview (screens C and D) that changes nothing, and an apply that uses the
preview. Apply checks the original connection and app state. Write-back also rereads the source.
"""
from __future__ import annotations

import hashlib
import logging
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.config import AppPaths
from app.core.errors import AppError
from app.db.database import Database, dumps_json, new_id, utc_now_iso
from app.services import production_receipts as receipts
from app.services import repo
from app.services.review import Review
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
    match_source_lines,
    reorder_moves,
    template_row,
    writeback_diff,
)
from app.sync.values import (
    cell_value,
    clean_text,
    generate_flag,
    line_fields,
    number_text,
    parse_number,
)

log = logging.getLogger(__name__)

KINDS = ("google", "xlsx", "ods", "csv")
SUFFIXES = {"xlsx": (".xlsx", ".xlsm"), "ods": (".ods",), "csv": (".csv",)}
PREVIEW_TTL = 3600.0
SOURCE_IDENTITY = ("id", "kind", "locator", "tab_name", "tab_id", "id_prefix")


@dataclass
class _Connection:
    lock: threading.RLock = field(default_factory=threading.RLock)
    writeback_lock: threading.Lock = field(default_factory=threading.Lock)
    version: int = 0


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
    connection_version: int = 0


def _error(exc: SourceReadError) -> AppError:
    status = 409 if exc.code in ("source_open_in_excel", "source_locked", "source_changed",
                                 "app_changed", "writeback_uncertain") else 400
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
        self._connections: dict[str, _Connection] = {}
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

    def connect(self, project_id: str, kind: str, locator: str, tab_name: str = "", id_prefix: str = "", *, review: Review | None = None) -> dict[str, Any]:
        resolved = self._resolve_source(kind, locator, tab_name, id_prefix)
        if review:
            table = self._read(resolved)
            columns = map_header(table.header)
            if columns.missing_required or columns.duplicates:
                raise AppError("columns_invalid", status=422)
        guard = self.db.readonly() if review and review.token is None else self.source_change(project_id)
        with guard as conn:
            self._project(conn, project_id)
            if review:
                row = conn.execute("SELECT * FROM sources WHERE project_id=?", (project_id,)).fetchone()
                lines, baselines, app_hash = self._app_state(conn, project_id)
                parsed = checks.parse(table, columns, id_prefix)
                diff = import_diff(parsed, columns, lines, baselines)
                preview = review.preview({
                    "project_id": project_id, "old": row["display_name"] if row else None,
                    "new": resolved["display_name"], "tab_name": tab_name, "rows": len(table.rows),
                    "columns": {key: table.header[index] for key, index in columns.known.items()},
                    "issues": [issue.as_dict() for issue in parsed.issues + diff.issues],
                    "if_imported": {"new": len(diff.new), "changed": len(diff.changes),
                                    "conflicts": len(diff.conflicts), "gone": len(diff.gone)},
                }, [resolved, dict(row) if row else None, app_hash, table.header, repr(table.rows)])
                if preview:
                    return preview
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
        with self.source_change(project_id) as conn:
            conn.execute("DELETE FROM sources WHERE project_id = ?", (project_id,))

    def _connection(self, project_id: str) -> _Connection:
        with self._lock:
            connection = self._connections.get(project_id)
            if connection is None:
                connection = self._connections[project_id] = _Connection()
            return connection

    @contextmanager
    def source_operation(self, project_id: str) -> Iterator[None]:
        """Keep script export and write-back from writing the same project's source concurrently."""
        with self._connection(project_id).lock:
            yield

    @contextmanager
    def source_change(self, project_id: str) -> Iterator[sqlite3.Connection]:
        """Serialize connection changes with the write-back side effects for this project."""
        connection = self._connection(project_id)
        with connection.lock:
            with self.db.transaction() as conn:
                yield conn
            connection.version += 1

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
        lines = [dict(r) for r in conn.execute("SELECT * FROM lines WHERE project_id = ? ORDER BY order_value, created_at, rowid", (project_id,))]
        baselines: dict[str, dict[str, str]] = {}
        digest = hashlib.sha256()
        for line in lines:
            digest.update(dumps_json(line).encode())
        for row in conn.execute(
            "SELECT b.line_id, b.column_key, b.value FROM line_baseline b JOIN lines l ON l.id = b.line_id "
            "WHERE l.project_id = ? ORDER BY b.line_id, b.column_key", (project_id,)):
            baselines.setdefault(row["line_id"], {})[row["column_key"]] = row["value"]
            digest.update(dumps_json(tuple(row)).encode())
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
            for key in [k for k, p in self._previews.items() if now - p.created >= PREVIEW_TTL]:
                del self._previews[key]
            preview_id = new_id()
            self._previews[preview_id] = preview
        return preview_id

    def _claim(self, preview_id: str, kind: str, project_id: str) -> _Preview:
        with self._lock:
            preview = self._previews.get(preview_id)
            if preview is None or preview.kind != kind or preview.project_id != project_id:
                raise AppError("preview_expired", status=409)
            del self._previews[preview_id]
        self._check_age(preview)
        return preview

    def _check_age(self, preview: _Preview) -> None:
        if time.monotonic() - preview.created >= PREVIEW_TTL:
            raise AppError("preview_expired", status=409)

    def _preview_source(self, conn: Any, preview: _Preview, connection: _Connection) -> dict[str, Any]:
        self._check_age(preview)
        if connection.version != preview.connection_version:
            raise AppError("source_changed", status=409)
        source = self._need_source(conn, preview.project_id)
        if any(source[key] != preview.extra["source"][key] for key in SOURCE_IDENTITY):
            raise AppError("source_changed", status=409)
        return source

    def _need_source(self, conn: Any, project_id: str) -> dict[str, Any]:
        self._project(conn, project_id)
        row = conn.execute("SELECT * FROM sources WHERE project_id = ?", (project_id,)).fetchone()
        if row is None:
            raise AppError("source_not_connected", status=400)
        return dict(row)

    # ----------------------------------------------------------------------------- import
    def import_preview(self, project_id: str) -> dict[str, Any]:
        connection = self._connection(project_id)
        with connection.lock, self.db.readonly() as conn:
            source = self._need_source(conn, project_id)
            version = connection.version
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
        preview_id = self._store(_Preview("import", project_id, app_hash, time.monotonic(), table, header, parsed, diff,
                                          {"source": source}, version))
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

    def import_apply(self, project_id: str, preview_id: str, choices: dict[str, str], *, verify: bool = False) -> dict[str, Any]:
        preview = self._claim(preview_id, "import", project_id)
        diff: ImportDiff = preview.diff
        if verify:
            if set(choices) != {c["conflict_id"] for c in diff.conflicts}:
                raise AppError("validation_error", status=422)
            latest = self._read(preview.extra["source"])
            if latest.header != preview.table.header or latest.rows != preview.table.rows:
                raise AppError("source_changed", status=409)
        now = utc_now_iso()
        connection = self._connection(project_id)
        with connection.lock, self.db.transaction() as conn:
            self._preview_source(conn, preview, connection)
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
                conn.execute("UPDATE lines SET passthrough_json = ?, sheet_row_hint = ?, in_source = 1, match_key = ? WHERE id = ?",
                             (dumps_json(source.passthrough), source.row_number, source.key, line_id))
                for key in ("id", *RESULTS):
                    if key == "id":
                        self._baseline(conn, line_id, "id", source.id_text)
                    elif key in preview.header.known:
                        self._baseline(conn, line_id, key, clean_text(source.values.get(key, "")))
            for gone in diff.gone:
                conn.execute("UPDATE lines SET in_source = 0, updated_at = ? WHERE id = ?", (now, gone["line_id"]))
            conn.execute("UPDATE sources SET header_json = ?, last_imported_at = ? WHERE project_id = ?",
                         (dumps_json(preview.table.header), now, project_id))
        return {"added": len(diff.new), "changed": len(diff.changes), "conflicts": len(diff.conflicts),
                "gone": len(diff.gone), "restored": len(diff.restored)}

    def import_preview_new(self, kind: str, locator: str, tab_name: str = "", id_prefix: str = "", *, production=None, diagnose=False) -> dict[str, Any]:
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
            seq = receipts.setup_seq(conn) if production else None
        diff = import_diff(parsed, header, [], {})
        issues = parsed.issues + diff.issues + checks.check_characters(parsed.lines, characters)
        preview_id = None if diagnose else self._store(_Preview("new_project", "", "", time.monotonic(), table, header, parsed, diff,
            {"source": source, "production": production, "setup_seq": seq}))
        return {
            "preview_id": preview_id,
            "source": {k: source[k] for k in ("kind", "display_name", "tab_name", "last_imported_at")},
            "columns": {
                "known": [table.header[i] for _, i in sorted(header.known.items(), key=lambda kv: kv[1])],
                "passthrough": [name for _, name in header.passthrough],
            },
            "new": [{"id": s.id_text, "row": s.row_number, "speaker": s.values.get("speaker", ""), "text": s.values.get("text", ""),
                     "order": s.values.get("order", ""), "reading": s.values.get("reading", ""),
                     "generate": generate_flag(s.values.get("generate")),
                     **({"ref_set_name": s.values.get("ref_set_name", "")} if diagnose else {})} for s in diff.new],
            "changes": [],
            "passthrough_only": [],
            "gone": [],
            "restored": [],
            "conflicts": [],
            "issues": [i.as_dict() for i in issues],
            "next_id": max(parsed.next_id, 1),
        }

    def create_project_from_preview(self, name: str, preview_id: str, *, verify_csv: Path | None = None, production=None) -> dict[str, Any]:
        """Create the project, connect the source and import the previewed lines in one transaction (P-1)."""
        clean_name = name.strip()
        if not clean_name:
            raise AppError("validation_error", status=422, params={"fields": ["name"]})
        preview = self._claim(preview_id, "new_project", "")
        diff: ImportDiff = preview.diff
        source = preview.extra["source"]
        now = utc_now_iso()
        with self.db.transaction() as conn:
            self._check_age(preview)
            if preview.extra.get("production") != production or (production and (
                    receipts.setup_seq(conn) != preview.extra["setup_seq"] or
                    (production["id"] and receipts.lookup(conn, "production_csv", production["id"])))):
                raise AppError("preview_changed", status=409)
            if verify_csv is not None:
                blocked = {"id_empty", "id_duplicate", "id_formula", "generate_value_unknown", "number_invalid"}
                if (not diff.new or any(i.code in blocked for i in preview.parsed.issues)
                        or source["kind"] != "csv" or Path(source["locator"]) != verify_csv):
                    raise AppError("validation_error", status=422)
                if conn.execute(
                    "SELECT 1 FROM projects WHERE name=? AND deleted_at IS NULL", (clean_name,)
                ).fetchone():
                    raise AppError("preview_changed", status=409)
                current = self._read(source)
                if current.header != preview.table.header or current.rows != preview.table.rows:
                    raise AppError("source_changed", status=409)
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
            if production and production["id"]:
                receipts.record(conn, "production_csv", production["id"], {
                    "project_id": project_id, "added": len(diff.new), "signature": production["signature"],
                    "state": receipts.csv_state(conn, project_id)}, project_id)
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
        connection = self._connection(project_id)
        with connection.lock, self.db.readonly() as conn:
            source = self._need_source(conn, project_id)
            project = self._project(conn, project_id)
            version = connection.version
        self._require_writable(source)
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
                           {"last_row": last_row, "reorder": reorder, "source": source, "project": project,
                            "results": results}, version)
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
        by_key = match_source_lines(parsed, lines)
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

    def _require_writable(self, source: dict[str, Any]) -> None:
        can_write, blocker = self._write_capability(source)
        if not can_write:
            raise AppError("writeback_unavailable", status=400, params={"reason": blocker})

    def writeback_apply(self, project_id: str, preview_id: str, choices: dict[str, str], *, reorder_rows: bool = True) -> dict[str, Any]:
        preview = self._claim(preview_id, "writeback", project_id)
        connection = self._connection(project_id)
        with connection.writeback_lock:
            return self._recheck_writeback(preview, connection, choices, reorder_rows)

    def _recheck_writeback(
        self, preview: _Preview, connection: _Connection, choices: dict[str, str], reorder_rows: bool,
    ) -> dict[str, Any]:
        with connection.lock, self.db.readonly() as conn:
            source = self._preview_source(conn, preview, connection)
            self._require_writable(source)
        current = self._read(source)
        # Once validated, hold only this project's connection lock during external writes.
        # Ordinary line edits and other database writers can still commit.
        with connection.lock:
            with self.db.readonly() as conn:
                source = self._preview_source(conn, preview, connection)
                self._require_writable(source)
                if current.header != preview.table.header or current.rows != preview.table.rows:
                    raise AppError("source_changed", status=409)
                lines, _, app_hash = self._app_state(conn, preview.project_id)
                if app_hash != preview.app_hash or self._results(conn, lines) != preview.extra["results"]:
                    raise AppError("app_changed", status=409)
            return self._apply_writeback(preview, source, lines, choices, reorder_rows)

    def _apply_writeback(
        self, preview: _Preview, source: dict[str, Any], lines: list[dict[str, Any]],
        choices: dict[str, str], reorder_rows: bool,
    ) -> dict[str, Any]:
        diff: WritebackDiff = preview.diff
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
        external_write = bool(plan.cells or plan.new_headers or plan.appended or moves)
        backup_path = None
        rows: dict[str, int] = {}
        incomplete: str | None = None
        try:
            if external_write:
                backup_path, rows = self._write_source(preview, source, plan, moves)
        except google_source.MoveAfterWriteError as exc:
            incomplete = exc.error.code
        except PermissionError as exc:
            raise AppError("source_locked", status=409, params={"path": str(source["locator"])}) from exc
        except SourceReadError as exc:
            raise _error(exc) from exc
        try:
            skipped = self._record_writeback(preview, lines, plan, written, take_source, rows, external_write)
        except sqlite3.Error as exc:
            if not external_write:
                raise
            log.exception("Source written but the write-back database update failed")
            raise AppError("writeback_partial", status=409, params={"reason": "database_update_failed"}) from exc
        if skipped or incomplete:
            raise AppError("writeback_partial", status=409, params={"reason": incomplete or "app_changed"})
        return {"written_cells": len(plan.cells), "new_columns": len(plan.new_headers), "appended": len(plan.appended),
                "moved_rows": len(moves), "backup": backup_path}

    def _write_source(
        self, preview: _Preview, source: dict[str, Any], plan: WritePlan, moves: list[list[int]],
    ) -> tuple[str | None, dict[str, int]]:
        if source["kind"] == "google":
            return None, google_source.write(self.google(), source["locator"], source["tab_name"], plan,
                                             preview.extra["last_row"], [tuple(m) for m in moves],
                                             expected_tab_id=source["tab_id"])
        path = Path(source["locator"])
        project = preview.extra["project"]
        if source["kind"] == "csv":
            return self._write_csv(path, project, plan)
        if xlsx_source.is_open_elsewhere(path):
            raise SourceReadError("source_open_in_excel")
        folder = self.paths.projects_dir / project["folder_name"] / "source-backups"
        backup = xlsx_source.backup(path, folder)
        return str(backup), xlsx_source.write(path, source["tab_name"], plan)

    def _record_writeback(
        self, preview: _Preview, lines: list[dict[str, Any]], plan: WritePlan,
        written: list[tuple[str, str, str]], take_source: list[dict[str, Any]], rows: dict[str, int],
        external_write: bool,
    ) -> bool:
        now = utc_now_iso()
        with self.db.transaction() as conn:
            # Compare the actual rows under the write transaction, including edits made while
            # the external request was running. Baselines of confirmed external writes stay valid.
            changed: set[str] = set()
            if take_source:
                before = {line["id"]: line for line in lines}
                current, _, _ = self._app_state(conn, preview.project_id)
                current_by_id = {line["id"]: line for line in current}
                changed = {c["line_id"] for c in take_source if current_by_id.get(c["line_id"]) != before[c["line_id"]]}
                if changed and not external_write:
                    raise AppError("app_changed", status=409)
            for line_id, key, text in written:
                self._baseline(conn, line_id, key, text)
            for conflict in take_source:
                if conflict["line_id"] in changed:
                    continue
                fields = self._line_fields(conflict["key"], conflict["source"])
                if fields:
                    sets = ", ".join(f"{k} = ?" for k in fields)
                    conn.execute(f"UPDATE lines SET {sets}, updated_at = ? WHERE id = ?", (*fields.values(), now, conflict["line_id"]))
                self._baseline(conn, conflict["line_id"], conflict["key"], conflict["source"])
            for append in preview.diff.appended:
                for key, text in append["texts"].items():
                    self._baseline(conn, append["line_id"], key, text)
                conn.execute("UPDATE lines SET sheet_row_hint = ?, in_source = 1 WHERE id = ?", (rows.get(append["line_id"]), append["line_id"]))
            header = list(preview.table.header) + [""] * max(0, max((i for i, _ in plan.new_headers), default=-1) + 1 - len(preview.table.header))
            for index, name in plan.new_headers:
                header[index] = name
            conn.execute("UPDATE sources SET header_json = ?, last_written_at = ? WHERE project_id = ?",
                         (dumps_json(header), now, preview.project_id))
        return bool(changed)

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
