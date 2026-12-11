"""Compare and apply a work-screen history entry in one transaction."""
from __future__ import annotations

import sqlite3
import sys
from dataclasses import dataclass
from typing import Any, Literal

from app.core.errors import AppError
from app.core.security import is_within
from app.db.database import loads_json
from app.services.line_service import EDITABLE_FIELDS, TEXT_FIELDS, LineService, _stamp

LINE_FIELDS = EDITABLE_FIELDS | {"order_value", "adopted_take_id", "removed"}
TAKE_FIELDS = {"rating", "rejected"}
BOOL_FIELDS = {"generate", "dict_enabled", "dict_on_reading", "rejected"}
JSON_FIELDS: dict[str, Any] = {"cfg_override_json": {}, "dict_excludes_json": []}


@dataclass(frozen=True)
class Change:
    target: Literal["line", "take"]
    id: str
    expect: dict[str, Any]
    set: dict[str, Any]


def _invalid(field: str) -> AppError:
    return AppError("validation_error", status=422, params={"fields": [field]})


def _conflict(line: sqlite3.Row | None, *, id: str) -> AppError:
    params = {"line_id": line["line_id"], "source_id": line["source_id_text"]} if line else {"id": id}
    return AppError("undo_conflict", status=409, params=params)


def _value(field: str, row: sqlite3.Row | dict[str, Any]) -> Any:
    if field == "removed":
        return row["deleted_at"] is not None
    if field in BOOL_FIELDS:
        return bool(row[field])
    if field in JSON_FIELDS:
        return loads_json(row[field], JSON_FIELDS[field])
    return row[field]


class HistoryService:
    def __init__(self, lines: LineService) -> None:
        self.lines = lines

    def _validate(self, target: str, fields: dict[str, Any]) -> dict[str, Any]:
        allowed = LINE_FIELDS if target == "line" else TAKE_FIELDS
        for field in fields.keys() - allowed:
            raise AppError("unsupported_field", status=422, params={"field": field})

        clean = self.lines._validate({k: v for k, v in fields.items() if k in EDITABLE_FIELDS})
        for field, value in fields.items():
            if field == "order_value":
                if type(value) not in (int, float) or not -sys.float_info.max <= value <= sys.float_info.max:
                    raise _invalid(field)
                clean[field] = float(value)
            elif field == "adopted_take_id":
                if value is not None and (not isinstance(value, str) or not value):
                    raise _invalid(field)
                clean[field] = value
            elif field == "removed":
                if not isinstance(value, bool):
                    raise _invalid(field)
                clean["deleted_at"] = _stamp() if value else None
            elif field == "rejected":
                if not isinstance(value, bool):
                    raise _invalid(field)
                clean[field] = int(value)
            elif field == "rating":
                if value is not None and (type(value) is not int or not 1 <= value <= 5):
                    raise _invalid(field)
                clean[field] = value
        return clean

    def apply(self, project_id: str, changes: list[Change]) -> None:
        with self.lines.db.transaction() as conn:
            if conn.execute("SELECT 1 FROM projects WHERE id = ? AND deleted_at IS NULL", (project_id,)).fetchone() is None:
                raise AppError("not_found", status=404, params={"what": "project"})

            updates: dict[tuple[str, str], tuple[sqlite3.Row, dict[str, Any]]] = {}
            for change in changes:
                key = (change.target, change.id)
                if not change.set or change.set.keys() != change.expect.keys() or key in updates:
                    raise _invalid("changes")
                # Validate both snapshots. Compare the exact stored text and parsed JSON values.
                expected = self._validate(change.target, change.expect)
                values = self._validate(change.target, change.set)
                row = self._row(conn, project_id, change)
                if row is None or (row["deleted_at"] is not None and "removed" not in change.expect):
                    raise _conflict(row, id=change.id)
                if change.target == "take" and row["file_deleted_at"] is not None:
                    raise _conflict(row, id=change.id)
                # The before snapshot may contain whitespace from an imported script.
                for field in TEXT_FIELDS & values.keys():
                    values[field] = change.set[field]
                    expected[field] = change.expect[field]
                if any(_value(field, row) != _value(field, expected) for field in change.expect):
                    raise _conflict(row, id=change.id)
                if "order_value" in values:
                    values["order_text"] = repr(values["order_value"]).removesuffix(".0")
                updates[key] = (row, values)

            for (target, id), (row, values) in updates.items():
                if target == "line" and values.get("adopted_take_id") is not None:
                    take_id = values["adopted_take_id"]
                    take = conn.execute("SELECT * FROM takes WHERE id = ? AND line_id = ?", (take_id, id)).fetchone()
                    take_values = updates.get(("take", take_id), (None, {}))[1]
                    if take is None or not self._adoptable(take, take_values):
                        raise _conflict(row, id=id)
                if target == "take" and values.get("rejected"):
                    line_values = updates.get(("line", row["line_id"]), (None, {}))[1]
                    if line_values.get("adopted_take_id", row["adopted_take_id"]) == id:
                        raise _conflict(row, id=id)

            for (target, id), (_, values) in updates.items():
                table = "lines" if target == "line" else "takes"
                if target == "line":
                    values["updated_at"] = _stamp()
                sets = ", ".join(f"{field} = ?" for field in values)
                conn.execute(f"UPDATE {table} SET {sets} WHERE id = ?", (*values.values(), id))

    @staticmethod
    def _row(conn: sqlite3.Connection, project_id: str, change: Change) -> sqlite3.Row | None:
        if change.target == "line":
            return conn.execute("SELECT *, id AS line_id FROM lines WHERE id = ? AND project_id = ?",
                                (change.id, project_id)).fetchone()
        return conn.execute(
            "SELECT t.*, l.source_id_text, l.deleted_at, l.adopted_take_id FROM takes t "
            "JOIN lines l ON l.id = t.line_id WHERE t.id = ? AND l.project_id = ?",
            (change.id, project_id),
        ).fetchone()

    def _adoptable(self, take: sqlite3.Row, values: dict[str, Any]) -> bool:
        if values.get("rejected", take["rejected"]) or take["file_deleted_at"] is not None:
            return False
        try:
            path = (self.lines.paths.data_dir / take["file_rel_path"]).resolve()
            return is_within(path, self.lines.paths.data_dir) and path.is_file()
        except (OSError, ValueError, RuntimeError):
            return False
