"""Export a project's script to CSV, Excel (.xlsx) or a new Google Spreadsheet (stage 5a: E-2 to E-6).

Columns follow the exact import format in ``backend/app/sync/columns.py``: ID and editable voice
columns, then pass-through columns in first-seen order, then the computed result columns. Lines are
written in script order. Optionally connects the created script as the project's source script and
records ``line_baseline`` to match what was saved so unsynced marks clear immediately (E-4).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.config import AppPaths
from app.core.errors import AppError
from app.core.security import is_safe_name
from app.db.database import Database, dumps_json, loads_json, new_id, utc_now_iso
from app.services import repo
from app.services.settings_service import SettingsService
from app.services.sync_service import SyncService
from app.sources import csv_source, xlsx_source
from app.sources.csv_source import SourceReadError
from app.sync.columns import EDITABLE, GENERATE_SKIP, RESULTS, display_name, map_header
from app.sync.values import app_text, cell_value, clean_text

EXPORT_FORMATS = ("csv", "xlsx", "google")
BASE_KEYS = ("id", *EDITABLE)


@dataclass
class BuiltScript:
    header: list[str]
    csv_rows: list[list[str]]
    typed_rows: list[list[Any]]
    baselines: list[tuple[str, int, dict[str, str]]]  # (line_id, row_number, {col_key: text})


def _result_values(conn: Any, paths: AppPaths, lines: list[dict[str, Any]]) -> dict[str, dict[str, str]]:
    """Compute the 3 result columns identically to ``SyncService._results``."""
    results: dict[str, dict[str, str]] = {}
    for line in lines:
        values = {"result_adopted": "", "result_exported": "", "result_duration": ""}
        take = None
        if line["adopted_take_id"]:
            take = conn.execute(
                "SELECT * FROM takes WHERE id = ? AND file_deleted_at IS NULL",
                (line["adopted_take_id"],),
            ).fetchone()
        if take is not None:
            values["result_adopted"] = str((paths.data_dir / take["file_rel_path"]).resolve())
            values["result_duration"] = f"{take['duration_sec']:.2f}"
            export = conn.execute(
                "SELECT i.take_id, i.file_path FROM export_items i JOIN exports e ON e.id = i.export_id "
                "WHERE i.line_id = ? ORDER BY e.created_at DESC LIMIT 1",
                (line["id"],),
            ).fetchone()
            if export and export["take_id"] == take["id"] and Path(export["file_path"]).is_file():
                values["result_exported"] = export["file_path"]
        results[line["id"]] = values
    return results


def _collect_passthrough_names(lines: list[dict[str, Any]]) -> list[str]:
    """Pass-through column names across all lines in first-seen order, skipping known header names."""
    seen: set[str] = set()
    names: list[str] = []
    for line in lines:
        for entry in loads_json(line["passthrough_json"], []):
            if not isinstance(entry, list | tuple) or len(entry) < 1:
                continue
            name = str(entry[0]).strip()
            if not name or name in seen:
                continue
            if map_header([name]).known:
                continue
            seen.add(name)
            names.append(name)
    return names


def _typed_id(id_text: str) -> str | int:
    # Keep leading-zero IDs such as "0001" as strings so Excel/Sheets never strip zeros (decision 4-7).
    if id_text.isdigit() and (len(id_text) == 1 or not id_text.startswith("0")):
        return int(id_text)
    return id_text


def build_script_table(conn: Any, paths: AppPaths, lines: list[dict[str, Any]], *, english: bool) -> BuiltScript:
    passthrough_names = _collect_passthrough_names(lines)
    header = (
        [display_name(key, english) for key in BASE_KEYS]
        + passthrough_names
        + [display_name(key, english) for key in RESULTS]
    )
    results = _result_values(conn, paths, lines)
    csv_rows: list[list[str]] = []
    typed_rows: list[list[Any]] = []
    baselines: list[tuple[str, int, dict[str, str]]] = []

    for index, line in enumerate(lines):
        row_number = index + 2
        texts: dict[str, str] = {"id": clean_text(line["source_id_text"])}
        for key in EDITABLE:
            if key == "generate" and english:
                texts[key] = "" if line["generate"] else GENERATE_SKIP[1]
            else:
                texts[key] = app_text(key, line)
        line_results = results.get(line["id"], {})
        for key in RESULTS:
            texts[key] = clean_text(line_results.get(key, ""))

        pass_map: dict[str, str] = {}
        for entry in loads_json(line["passthrough_json"], []):
            if isinstance(entry, list | tuple) and len(entry) >= 2:
                col_name = str(entry[0]).strip()
                if col_name:
                    pass_map[col_name] = str(entry[1])

        csv_row: list[str] = [texts["id"]]
        typed_row: list[Any] = [_typed_id(texts["id"])]
        for key in EDITABLE:
            csv_row.append(texts[key])
            typed_row.append(cell_value(key, texts[key]))
        for name in passthrough_names:
            val = pass_map.get(name, "")
            csv_row.append(val)
            typed_row.append(val if val != "" else None)
        for key in RESULTS:
            csv_row.append(texts[key])
            typed_row.append(cell_value(key, texts[key]))

        csv_rows.append(csv_row)
        typed_rows.append(typed_row)
        baselines.append((line["id"], row_number, {k: clean_text(v) for k, v in texts.items()}))

    return BuiltScript(header=header, csv_rows=csv_rows, typed_rows=typed_rows, baselines=baselines)


def _validate_output_path(raw_path: str, fmt: str, *, overwrite: bool) -> Path:
    text = raw_path.strip()
    if not text:
        raise AppError("validation_error", status=422, params={"fields": ["path"]})
    target = Path(text)
    if not target.is_absolute() or ".." in target.parts or not is_safe_name(target.name):
        raise AppError("validation_error", status=422, params={"fields": ["path"]})
    expected = f".{fmt}"
    if target.suffix.lower() != expected:
        raise AppError("source_kind_mismatch", status=422, params={"suffix": target.suffix})
    if not target.parent.is_dir():
        raise AppError("source_not_found", status=404, params={"path": str(target.parent)})
    if target.exists():
        if target.is_dir():
            raise AppError("validation_error", status=422, params={"fields": ["path"]})
        if not overwrite:
            raise AppError("file_exists", status=409, params={"path": str(target)})
    return target


def _source_error(exc: SourceReadError) -> AppError:
    status = 409 if exc.code in ("file_locked", "source_locked", "source_open_in_excel") else 400
    return AppError(exc.code, status=status, params=exc.params)


def export_project_script(
    db: Database,
    paths: AppPaths,
    settings: SettingsService,
    sync: SyncService,
    *,
    project_id: str,
    fmt: str,
    path: str = "",
    title: str = "",
    connect_as_source: bool = False,
    overwrite: bool = False,
) -> dict[str, Any]:
    if fmt not in EXPORT_FORMATS:
        raise AppError("validation_error", status=422, params={"fields": ["format"]})
    english = settings.get_all().get("language") == "en"
    sheet_name = "Script" if english else "台本"

    with db.readonly() as conn:
        project_row = conn.execute(
            "SELECT * FROM projects WHERE id = ? AND deleted_at IS NULL",
            (project_id,),
        ).fetchone()
        if project_row is None:
            raise AppError("not_found", status=404, params={"what": "project"})
        project = dict(project_row)
        lines = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM lines WHERE project_id = ? AND deleted_at IS NULL ORDER BY order_value, created_at, rowid",
                (project_id,),
            )
        ]
        built = build_script_table(conn, paths, lines, english=english)

    target: Path | None = None
    created_google: dict[str, Any] | None = None
    try:
        if fmt == "csv":
            target = _validate_output_path(path, "csv", overwrite=overwrite)
            csv_source.create(target, [built.header, *built.csv_rows])
        elif fmt == "xlsx":
            target = _validate_output_path(path, "xlsx", overwrite=overwrite)
            xlsx_source.create(target, sheet_name, built.header, built.typed_rows)
        else:
            sheet_title = title.strip() or project["name"].strip() or sheet_name
            created_google = sync.google().create_spreadsheet(
                sheet_title,
                sheet_name,
                [built.header, *built.typed_rows],
            )
    except PermissionError as exc:
        raise AppError("file_locked", status=409, params={"path": str(target or path)}) from exc
    except SourceReadError as exc:
        raise _source_error(exc) from exc

    source_info: dict[str, Any] | None = None
    if connect_as_source:
        now = utc_now_iso()
        with sync.source_change(project_id) as conn:
            existing = conn.execute(
                "SELECT id, id_prefix FROM sources WHERE project_id = ?",
                (project_id,),
            ).fetchone()
            existing_prefix = str(existing["id_prefix"]) if existing and existing["id_prefix"] else ""
            # Keep an existing id_prefix only when every live line's match_key already uses it;
            # otherwise connect without a prefix and align match_keys if safe.
            if existing_prefix and all(
                line["match_key"] == existing_prefix + repo.match_key(line["source_id_text"])
                for line in lines
            ):
                id_prefix = existing_prefix
            else:
                id_prefix = ""
                desired = {line["id"]: repo.match_key(line["source_id_text"]) for line in lines}
                deleted_keys = {
                    r[0]
                    for r in conn.execute(
                        "SELECT match_key FROM lines WHERE project_id = ? AND deleted_at IS NOT NULL",
                        (project_id,),
                    )
                }
                if len(set(desired.values())) == len(desired) and not (set(desired.values()) & deleted_keys):
                    for line in lines:
                        new_key = desired[line["id"]]
                        if line["match_key"] != new_key:
                            conn.execute("UPDATE lines SET match_key = ? WHERE id = ?", (new_key, line["id"]))

            if fmt == "google":
                assert created_google is not None
                locator = created_google["spreadsheet_id"]
                tab_name = created_google["tab_name"]
                tab_id = created_google["sheet_id"]
                display_name_val = f"{created_google['title']} / {tab_name}"
                csv_enc, csv_nl = "", ""
            elif fmt == "xlsx":
                assert target is not None
                locator = str(target)
                tab_name = sheet_name
                tab_id = None
                display_name_val = f"{target.name} / {sheet_name}"
                csv_enc, csv_nl = "", ""
            else:
                assert target is not None
                locator = str(target)
                tab_name = ""
                tab_id = None
                display_name_val = target.name
                csv_enc, csv_nl = "utf-8-sig", "\r\n"

            if existing:
                conn.execute(
                    "UPDATE sources SET kind = ?, locator = ?, tab_name = ?, tab_id = ?, display_name = ?, "
                    "id_prefix = ?, header_json = ?, csv_encoding = ?, csv_newline = ?, "
                    "last_imported_at = ?, last_written_at = ? WHERE project_id = ?",
                    (
                        fmt, locator, tab_name, tab_id, display_name_val,
                        id_prefix, dumps_json(built.header), csv_enc, csv_nl,
                        now, now, project_id,
                    ),
                )
            else:
                conn.execute(
                    "INSERT INTO sources (id, project_id, kind, locator, tab_name, tab_id, display_name, "
                    "id_prefix, header_json, csv_encoding, csv_newline, last_imported_at, last_written_at, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        new_id(), project_id, fmt, locator, tab_name, tab_id, display_name_val,
                        id_prefix, dumps_json(built.header), csv_enc, csv_nl, now, now, now,
                    ),
                )

            for line_id, row_number, row_baselines in built.baselines:
                conn.execute("DELETE FROM line_baseline WHERE line_id = ?", (line_id,))
                for col_key, val in row_baselines.items():
                    conn.execute(
                        "INSERT INTO line_baseline (line_id, column_key, value) VALUES (?, ?, ?)",
                        (line_id, col_key, val),
                    )
                conn.execute(
                    "UPDATE lines SET in_source = 1, sheet_row_hint = ? WHERE id = ?",
                    (row_number, line_id),
                )
        source_info = sync.source(project_id)

    return {
        "format": fmt,
        "path": str(target) if target is not None else None,
        "spreadsheet_id": created_google["spreadsheet_id"] if created_google else None,
        "url": created_google["url"] if created_google else None,
        "tab_name": created_google["tab_name"] if created_google else (sheet_name if fmt == "xlsx" else ""),
        "lines": len(lines),
        "connected": bool(connect_as_source),
        "source": source_info,
    }
