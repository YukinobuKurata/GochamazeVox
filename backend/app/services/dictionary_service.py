"""Dictionary storage and the speech text shared by generation and its preview."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import sqlite3
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.core.errors import AppError
from app.db.database import Database, dumps_json, loads_json, new_id
from app.domain.dictionary import Entry, Matcher, Reading
from app.services.review import Review

MatchMode = Literal["exact", "word_boundary", "case_insensitive"]
_EMPTY = Matcher(())
_COLUMNS = ("surface", "reading", "match_mode", "enabled", "memo")
_JA_COLUMNS = ("言葉", "読み方", "一致の仕方", "有効", "メモ")
_MODES = {"完全一致": "exact", "英単語の区切り": "word_boundary", "大文字と小文字を区別しない": "case_insensitive"}


class EntryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    surface: str = Field(min_length=1, max_length=1000)
    reading: str = Field(min_length=1, max_length=1000)
    match_mode: MatchMode = "exact"
    enabled: bool = True
    memo: str = Field(default="", max_length=5000)

    @field_validator("surface", "reading", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


def _entry(row: Mapping[str, Any]) -> Entry:
    return Entry(row["id"], row["surface"], row["reading"], row["match_mode"], bool(row["enabled"]))


def _entry_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {**dict(row), "enabled": bool(row["enabled"])}


def _missing(what: str) -> AppError:
    return AppError("not_found", status=404, params={"what": what})


def _invalid() -> AppError:
    return AppError("dictionary_invalid", status=422)


class ProjectReading:
    """Load a project's dictionary entries once and reuse matchers across its lines."""

    def __init__(self, conn: sqlite3.Connection, project_id: str, enabled_override: tuple[str, bool] | None = None) -> None:
        self.common: list[Entry] = []
        self.project: list[Entry] = []
        self.speakers: dict[str, list[Entry]] = {}
        self.matchers: dict[tuple[str, frozenset[str]], Matcher] = {}
        for row in conn.execute(
            "SELECT e.*, d.kind, TRIM(c.display_name) AS speaker FROM dictionary_entries e "
            "JOIN dictionaries d ON d.id = e.dictionary_id "
            "LEFT JOIN project_dictionaries pd ON pd.dictionary_id = d.id AND pd.project_id = :project "
            "LEFT JOIN characters c ON d.kind = 'character' AND c.id = d.owner_id AND c.deleted_at IS NULL "
            "WHERE (d.kind = 'project' AND d.owner_id = :project) OR (d.kind = 'common' AND pd.project_id IS NOT NULL) "
            "OR (c.id IS NOT NULL AND c.id = (SELECT c2.id FROM characters c2 WHERE c2.deleted_at IS NULL "
            "AND TRIM(c2.display_name) = TRIM(c.display_name) ORDER BY c2.rowid LIMIT 1)) "
            "ORDER BY pd.sort_order, d.sort_order, d.id, e.sort_order, e.id", {"project": project_id},
        ):
            value = _entry(row)
            if enabled_override is not None and value.id == enabled_override[0]:
                value = Entry(value.id, value.surface, value.reading, value.match_mode, enabled_override[1])
            if row["kind"] == "project":
                self.project.append(value)
            elif row["kind"] == "common":
                self.common.append(value)
            elif row["speaker"]:
                self.speakers.setdefault(row["speaker"], []).append(value)

    def apply(self, line: Mapping[str, Any]) -> Reading:
        reading = line["reading"].strip()
        source = reading or line["text"].strip()
        if not line["dict_enabled"] or (reading and not line["dict_on_reading"]):
            return _EMPTY.apply(source)
        speaker = line["speaker"].strip()
        excludes = frozenset(loads_json(line["dict_excludes_json"], []))
        key = (speaker, excludes)
        if key not in self.matchers:
            entries = (*self.project, *self.speakers.get(speaker, ()), *self.common)
            self.matchers[key] = Matcher(entry for entry in entries if entry.id not in excludes)
        return self.matchers[key].apply(source)


def _dictionary(conn: sqlite3.Connection, dictionary_id: str) -> sqlite3.Row:
    row = conn.execute(
        "SELECT d.* FROM dictionaries d WHERE d.id = ? AND (d.kind = 'common' "
        "OR (d.kind = 'character' AND EXISTS (SELECT 1 FROM characters c WHERE c.id = d.owner_id AND c.deleted_at IS NULL)) "
        "OR (d.kind = 'project' AND EXISTS (SELECT 1 FROM projects p WHERE p.id = d.owner_id AND p.deleted_at IS NULL)))",
        (dictionary_id,),
    ).fetchone()
    if row is None:
        raise _missing("dictionary")
    return row


def _entries(conn: sqlite3.Connection, dictionary_id: str) -> list[dict[str, Any]]:
    return [_entry_dict(row) for row in conn.execute(
        "SELECT * FROM dictionary_entries WHERE dictionary_id = ? ORDER BY sort_order, id", (dictionary_id,),
    )]


def _ordered_ids(conn: sqlite3.Connection, project_id: str) -> list[str]:
    return [row[0] for row in conn.execute(
        "SELECT pd.dictionary_id FROM project_dictionaries pd JOIN dictionaries d ON d.id = pd.dictionary_id "
        "WHERE pd.project_id = ? ORDER BY pd.sort_order, d.sort_order, d.id", (project_id,),
    )]


def _write_project_order(conn: sqlite3.Connection, project_id: str, ids: Sequence[str]) -> None:
    conn.execute("DELETE FROM project_dictionaries WHERE project_id = ?", (project_id,))
    conn.executemany(
        "INSERT INTO project_dictionaries (project_id, dictionary_id, sort_order) VALUES (?, ?, ?)",
        [(project_id, item, index) for index, item in enumerate(ids)],
    )


def _active_projects(conn: sqlite3.Connection) -> list[dict[str, str]]:
    return [dict(row) for row in conn.execute("SELECT id, name FROM projects WHERE deleted_at IS NULL ORDER BY name, id")]


def _snapshot(
    conn: sqlite3.Connection, dictionary: sqlite3.Row, enabled_override: tuple[str, bool] | None = None,
) -> dict[str, tuple[sqlite3.Row, Reading]]:
    """Evaluate only lines in projects/speakers that can use this dictionary."""
    kind = dictionary["kind"]
    if kind == "project":
        where = "l.project_id = ?"
    elif kind == "character":
        where = "TRIM(l.speaker) = (SELECT TRIM(display_name) FROM characters WHERE id = ?)"
    else:
        where = "EXISTS (SELECT 1 FROM project_dictionaries pd WHERE pd.project_id = l.project_id AND pd.dictionary_id = ?)"
    rows = conn.execute(
        "SELECT l.id, l.project_id, l.source_id_text, l.speaker, l.text, l.reading, l.dict_enabled, l.dict_on_reading, "
        "l.dict_excludes_json, p.name AS project_name "
        "FROM lines l JOIN projects p ON p.id = l.project_id WHERE l.deleted_at IS NULL AND p.deleted_at IS NULL AND "
        f"{where} ORDER BY p.name, p.id, l.order_value, l.id", (dictionary["owner_id"] or dictionary["id"],),
    )
    matchers: dict[str, ProjectReading] = {}
    out = {}
    for row in rows:
        project_id = row["project_id"]
        if project_id not in matchers:
            matchers[project_id] = ProjectReading(conn, project_id, enabled_override)
        out[row["id"]] = (row, matchers[project_id].apply(row))
    return out


def _impact(
    before: dict[str, tuple[sqlite3.Row, Reading]], after: dict[str, tuple[sqlite3.Row, Reading]],
) -> dict[str, Any]:
    projects: dict[str, dict[str, Any]] = {}
    for line_id, (row, previous) in before.items():
        current = after[line_id][1]
        if previous.text != current.text:
            project = projects.setdefault(row["project_id"], {"id": row["project_id"], "name": row["project_name"], "lines": []})
            project["lines"].append({
                "id": line_id, "source_id": row["source_id_text"], "text": row["text"],
                "before": previous.text, "after": current.text,
            })
    return {"count": sum(len(project["lines"]) for project in projects.values()), "projects": list(projects.values())}


class DictionaryService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def catalog(self) -> dict[str, Any]:
        with self.db.readonly() as conn:
            conn.execute("BEGIN")
            dictionaries = [dict(row) for row in conn.execute(
                "SELECT d.id, d.kind, d.owner_id, COALESCE(c.display_name, p.name, d.name) AS name, d.sort_order, "
                "d.use_for_new_projects, c.speaker_group_id, "
                "(SELECT COUNT(*) FROM dictionary_entries e WHERE e.dictionary_id = d.id) AS entry_count "
                "FROM dictionaries d "
                "LEFT JOIN characters c ON d.kind = 'character' AND c.id = d.owner_id AND c.deleted_at IS NULL "
                "LEFT JOIN projects p ON d.kind = 'project' AND p.id = d.owner_id AND p.deleted_at IS NULL "
                "WHERE d.kind = 'common' OR c.id IS NOT NULL OR p.id IS NOT NULL "
                "ORDER BY d.sort_order, c.sort_order, name, d.id",
            )]
            speaker_groups = [dict(row) for row in conn.execute("SELECT id, name FROM speaker_groups ORDER BY sort_order, created_at, id")]
            projects = _active_projects(conn)
            links: dict[str, list[str]] = {}
            active = {row["id"] for row in projects}
            for row in conn.execute("SELECT project_id, dictionary_id FROM project_dictionaries"):
                if row["project_id"] in active:
                    links.setdefault(row["dictionary_id"], []).append(row["project_id"])
        for item in dictionaries:
            item.update(project_ids=links.get(item["id"], []), use_for_new_projects=bool(item["use_for_new_projects"]))
        return {"dictionaries": dictionaries, "projects": projects, "speaker_groups": speaker_groups}

    def create(self, name: str) -> dict[str, str]:
        if not name.strip():
            raise _invalid()
        dictionary_id = new_id()
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO dictionaries (id, kind, name, sort_order) "
                "SELECT ?, 'common', ?, COALESCE(MAX(sort_order), -1) + 1 FROM dictionaries WHERE kind = 'common'",
                (dictionary_id, name.strip()),
            )
        return {"id": dictionary_id}

    def rename(self, dictionary_id: str, name: str) -> None:
        if not name.strip():
            raise _invalid()
        with self.db.transaction() as conn:
            dictionary = _dictionary(conn, dictionary_id)
            if dictionary["kind"] != "common":
                raise _invalid()
            conn.execute("UPDATE dictionaries SET name = ? WHERE id = ?", (name.strip(), dictionary_id))

    def delete(self, dictionary_id: str) -> None:
        with self.db.transaction() as conn:
            dictionary = _dictionary(conn, dictionary_id)
            if dictionary["kind"] == "common":
                conn.execute("DELETE FROM dictionaries WHERE id = ?", (dictionary_id,))
            else:
                conn.execute("DELETE FROM dictionary_entries WHERE dictionary_id = ?", (dictionary_id,))

    def entries(self, dictionary_id: str) -> list[dict[str, Any]]:
        with self.db.readonly() as conn:
            conn.execute("BEGIN")
            dictionary = _dictionary(conn, dictionary_id)
            entries = _entries(conn, dictionary_id)
            hits = Counter(entry_id for _, reading in _snapshot(conn, dictionary).values() for entry_id in reading.applied)
        return [{**entry, "usage": hits[entry["id"]]} for entry in entries]

    def apply_text(self, dictionary_id: str, text: str) -> dict[str, Any]:
        with self.db.readonly() as conn:
            conn.execute("BEGIN")
            _dictionary(conn, dictionary_id)
            entries = _entries(conn, dictionary_id)
        reading = Matcher(map(_entry, entries)).apply(text, with_spans=True)
        # Half-open offsets in Unicode code points in the returned text.
        return {"text": reading.text, "spans": reading.spans}

    def edit(self, dictionary_id: str, entry_id: str | None, value: EntryInput | None, *, review: Review | None = None) -> dict[str, Any]:
        with self.db.transaction() as conn:
            dictionary = _dictionary(conn, dictionary_id)
            before = _snapshot(conn, dictionary)
            if review:
                conn.execute("SAVEPOINT entry_preview")
            if entry_id is not None and not conn.execute(
                "SELECT 1 FROM dictionary_entries WHERE dictionary_id = ? AND id = ?", (dictionary_id, entry_id),
            ).fetchone():
                raise _missing("dictionary_entry")
            if value is None:
                conn.execute("DELETE FROM dictionary_entries WHERE id = ?", (entry_id,))
            else:
                duplicate = conn.execute(
                    "SELECT id FROM dictionary_entries WHERE dictionary_id = ? AND surface = ?",
                    (dictionary_id, value.surface),
                ).fetchone()
                if duplicate and duplicate["id"] != entry_id:
                    raise AppError("dictionary_duplicate", status=409)
                entry_id = _save_entry(conn, dictionary_id, entry_id, value)
            after = _snapshot(conn, dictionary)
            if review and value is not None:
                scope = {key: dictionary[key] for key in ("id", "kind", "owner_id", "name")}
                preview = review.preview({"dictionary": scope, "entry": value.model_dump(), "impact": _impact(before, after)},
                                         [dictionary_id, dict(dictionary)])
                if preview:
                    conn.execute("ROLLBACK TO entry_preview")
                    return preview
        hits = Counter(item for _, reading in after.values() for item in reading.applied)
        return {"id": entry_id, "impact": _impact(before, after), "usage": dict(hits)}

    def transfer(
        self, dictionary_id: str, entry_id: str, target_id: str, *, copy: bool, overwrite: bool, apply: bool,
    ) -> dict[str, Any]:
        """Move or copy one entry to another dictionary (docs/STAGE_S.md S-8).

        Without ``apply`` nothing is saved: the answer says whether the target already has the same word and which
        lines would read differently (as if the same word there were overwritten). With ``apply`` a same word in the
        target is replaced only when ``overwrite`` is given.
        """
        with self.db.transaction() as conn:
            source = _dictionary(conn, dictionary_id)
            target = _dictionary(conn, target_id)
            if target_id == dictionary_id:
                raise _invalid()
            row = conn.execute(
                "SELECT * FROM dictionary_entries WHERE dictionary_id = ? AND id = ?", (dictionary_id, entry_id),
            ).fetchone()
            if row is None:
                raise _missing("dictionary_entry")
            same = conn.execute(
                "SELECT id FROM dictionary_entries WHERE dictionary_id = ? AND surface = ?", (target_id, row["surface"]),
            ).fetchone()
            if apply and same and not overwrite:
                raise AppError("dictionary_duplicate", status=409)

            def lines() -> dict[str, tuple[sqlite3.Row, Reading]]:
                return {**_snapshot(conn, source), **_snapshot(conn, target)}

            conn.execute("SAVEPOINT transfer")
            before = lines()
            value = EntryInput(
                surface=row["surface"], reading=row["reading"], match_mode=row["match_mode"],
                enabled=bool(row["enabled"]), memo=row["memo"],
            )
            new_id_ = _save_entry(conn, target_id, same["id"] if same else None, value)
            if not copy:
                conn.execute("DELETE FROM dictionary_entries WHERE id = ?", (entry_id,))
            result = {"conflict": same is not None, "impact": _impact(before, lines()), "id": new_id_ if apply else None}
            if not apply:
                conn.execute("ROLLBACK TO transfer")  # only looking: undo the trial change
            conn.execute("RELEASE transfer")
        return result

    def impact(self, dictionary_id: str, entry_id: str) -> dict[str, Any]:
        with self.db.readonly() as conn:
            conn.execute("BEGIN")
            dictionary = _dictionary(conn, dictionary_id)
            row = conn.execute(
                "SELECT 1 FROM dictionary_entries WHERE dictionary_id = ? AND id = ?", (dictionary_id, entry_id),
            ).fetchone()
            if row is None:
                raise _missing("dictionary_entry")
            before = _snapshot(conn, dictionary, (entry_id, False))
            after = _snapshot(conn, dictionary, (entry_id, True))
        return _impact(before, after)

    def reorder(self, ids: list[str], dictionary_id: str | None = None) -> None:
        with self.db.transaction() as conn:
            if dictionary_id is None:
                expected = [row[0] for row in conn.execute("SELECT id FROM dictionaries WHERE kind = 'common'")]
            else:
                _dictionary(conn, dictionary_id)
                expected = [row["id"] for row in _entries(conn, dictionary_id)]
            if len(ids) != len(expected) or set(ids) != set(expected):
                raise _invalid()
            statement = "UPDATE dictionaries SET sort_order = ? WHERE id = ?" if dictionary_id is None else (
                "UPDATE dictionary_entries SET sort_order = ? WHERE id = ?"
            )
            conn.executemany(statement, enumerate(ids))

    def project_choices(self, project_id: str, ids: list[str] | None = None) -> list[str]:
        with self.db.transaction() if ids is not None else self.db.readonly() as conn:
            if not conn.execute("SELECT 1 FROM projects WHERE id = ? AND deleted_at IS NULL", (project_id,)).fetchone():
                raise _missing("project")
            if ids is None:
                return _ordered_ids(conn, project_id)
            common = {row[0] for row in conn.execute("SELECT id FROM dictionaries WHERE kind = 'common'")}
            if len(ids) != len(set(ids)) or not set(ids) <= common:
                raise _invalid()
            _write_project_order(conn, project_id, ids)
            return ids

    def dictionary_choices(self, dictionary_id: str, project_ids: list[str], use_for_new: bool) -> None:
        with self.db.transaction() as conn:
            dictionary = _dictionary(conn, dictionary_id)
            active = {project["id"] for project in _active_projects(conn)}
            selected = set(project_ids)
            if dictionary["kind"] != "common" or not selected <= active:
                raise _invalid()
            conn.execute("UPDATE dictionaries SET use_for_new_projects = ? WHERE id = ?", (use_for_new, dictionary_id))
            associated = {row[0] for row in conn.execute(
                "SELECT project_id FROM project_dictionaries WHERE dictionary_id = ?", (dictionary_id,),
            )}
            for project_id in selected - associated:
                _write_project_order(conn, project_id, [*_ordered_ids(conn, project_id), dictionary_id])
            conn.executemany("DELETE FROM project_dictionaries WHERE project_id = ? AND dictionary_id = ?",
                             [(project_id, dictionary_id) for project_id in (associated & active) - selected])

    def export(self, dictionary_id: str, format_: str) -> str:
        with self.db.readonly() as conn:
            _dictionary(conn, dictionary_id)
            rows = [{key: row[key] for key in _COLUMNS} for row in _entries(conn, dictionary_id)]
        if format_ == "json":
            return json.dumps(rows, ensure_ascii=False, indent=2)
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(_JA_COLUMNS)
        writer.writerows([row[key] for key in _COLUMNS] for row in rows)
        return "\ufeff" + output.getvalue()

    def import_entries(self, dictionary_id: str, values: list[EntryInput], token: str | None = None) -> dict[str, Any]:
        with self.db.transaction() if token is not None else self.db.readonly() as conn:
            _dictionary(conn, dictionary_id)
            existing = {row["surface"]: row for row in _entries(conn, dictionary_id)}
            surfaces = {entry.surface for entry in values}
            if len(surfaces) != len(values):
                raise _invalid()
            rows = [entry.model_dump() for entry in values]
            digest = hashlib.sha256(dumps_json([dictionary_id, rows, existing]).encode()).hexdigest()
            count = len(surfaces & existing.keys())
            if token is not None:
                if token != digest:
                    raise AppError("preview_expired", status=409)
                for value in values:
                    previous = existing.get(value.surface)
                    _save_entry(conn, dictionary_id, previous["id"] if previous else None, value)
        return {"add": len(values) - count, "replace": count, "entries": rows, "token": digest}


def _save_entry(conn: sqlite3.Connection, dictionary_id: str, entry_id: str | None, value: EntryInput) -> str:
    row = value.model_dump()
    if entry_id is not None:
        conn.execute(
            "UPDATE dictionary_entries SET surface = :surface, reading = :reading, match_mode = :match_mode, "
            "enabled = :enabled, memo = :memo WHERE id = :id", {**row, "id": entry_id},
        )
        return entry_id
    entry_id = new_id()
    conn.execute(
        "INSERT INTO dictionary_entries (id, dictionary_id, surface, reading, match_mode, enabled, memo, sort_order) "
        "SELECT :id, :dictionary_id, :surface, :reading, :match_mode, :enabled, :memo, COALESCE(MAX(sort_order), -1) + 1 "
        "FROM dictionary_entries WHERE dictionary_id = :dictionary_id",
        {**row, "id": entry_id, "dictionary_id": dictionary_id},
    )
    return entry_id


def parse_import(format_: str, content: str) -> list[EntryInput]:
    try:
        if format_ == "json":
            data = json.loads(content.lstrip("\ufeff"))
            if not isinstance(data, list):
                raise _invalid()
            return [EntryInput.model_validate(row) for row in data]
        reader = csv.reader(io.StringIO(content.lstrip("\ufeff"), newline=""), strict=True)
        return table_entries(next(reader, []), reader)
    except (ValueError, csv.Error):
        raise _invalid() from None


def table_entries(header: Sequence[str], rows: Iterable[Sequence[str]]) -> list[EntryInput]:
    aliases = dict(zip(_JA_COLUMNS, _COLUMNS, strict=True))
    keys = [aliases.get(name.strip(), name.strip()) for name in header]
    if not {"surface", "reading"} <= set(keys) or any(keys.count(column) > 1 for column in _COLUMNS):
        raise _invalid()
    entries = []
    for values in rows:
        if not any(value.strip() for value in values):
            continue
        row: dict[str, Any] = {key: value for key, value in zip(keys, values, strict=False) if key in _COLUMNS}
        mode = row.get("match_mode", "").strip()
        row["match_mode"] = _MODES.get(mode, mode) or "exact"
        enabled = row.get("enabled", "").strip().lower()
        row["enabled"] = {"無効": "false", "有効": "true"}.get(enabled, enabled) or True
        try:
            entries.append(EntryInput.model_validate(row))
        except ValidationError:
            raise _invalid() from None
    return entries
