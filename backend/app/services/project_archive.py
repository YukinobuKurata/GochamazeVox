"""Copy a project's editable data and its optional take audio into a new project."""
from __future__ import annotations

import re
import shutil
import sqlite3
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from zipfile import BadZipFile, ZipFile

from app.core.config import APP_VERSION, AppPaths
from app.core.errors import AppError
from app.core.security import is_within, safe_join
from app.db.database import Database, dumps_json, loads_json, new_id
from app.db.migrations import latest_version
from app.services import repo
from app.services.archive_files import (
    extract_member,
    member_path,
    new_zip,
    read_manifest,
    zip_members,
)


def _rows(conn: sqlite3.Connection, sql: str, key: str) -> list[dict[str, Any]]:
    return [dict(row) for row in conn.execute(sql, (key,))]


def _snapshot(conn: sqlite3.Connection, project_id: str, with_takes: bool) -> dict[str, Any]:
    project = conn.execute("SELECT * FROM projects WHERE id=? AND deleted_at IS NULL", (project_id,)).fetchone()
    if project is None:
        raise AppError("not_found", status=404, params={"what": "project"})
    source = conn.execute(
        "SELECT kind,locator,tab_name,tab_id,display_name FROM sources WHERE project_id=?", (project_id,),
    ).fetchone()
    return {
        "format": 1,
        "app_version": APP_VERSION,
        "db_version": conn.execute("PRAGMA user_version").fetchone()[0],
        "project": dict(project),
        "source": dict(source) if source is not None else None,
        "lines": _rows(conn, "SELECT * FROM lines WHERE project_id=?", project_id),
        "takes": _rows(conn, "SELECT takes.* FROM takes JOIN lines ON lines.id=takes.line_id "
                      "WHERE lines.project_id=?", project_id) if with_takes else [],
        "dictionaries": _rows(conn, "SELECT * FROM dictionaries WHERE kind='project' AND owner_id=?", project_id),
        "entries": _rows(conn, "SELECT e.* FROM dictionary_entries e JOIN dictionaries d ON d.id=e.dictionary_id "
                        "WHERE d.kind='project' AND d.owner_id=?", project_id),
        "speakers": _rows(conn, "SELECT DISTINCT c.slug AS id,c.display_name AS name "
                          "FROM characters c JOIN lines l ON l.speaker=TRIM(c.display_name) "
                          "WHERE l.project_id=? AND c.deleted_at IS NULL", project_id),
    }


def _take_member(take: dict[str, Any], folder_name: str) -> str:
    parts = member_path(take["file_rel_path"])
    if len(parts) != 4 or parts[:3] != ("projects", folder_name, "takes"):
        raise ValueError("take outside project's takes folder")
    return "/".join(parts[2:])


def _name(conn: sqlite3.Connection, original: str, *, duplicate: bool) -> str:
    serial = 1 if duplicate else 0
    while True:
        suffix = (
            "（コピー）" if serial == 1 else f"（コピー {serial}）"
        ) if duplicate else (f"（{serial}）" if serial else "")
        name = original[:200 - len(suffix)] + suffix
        if not conn.execute("SELECT 1 FROM projects WHERE name=? AND deleted_at IS NULL", (name,)).fetchone():
            return name
        serial = max(serial + 1, 2)


def _insert(conn: sqlite3.Connection, table: str, rows: list[dict[str, Any]]) -> None:
    # SQL identifiers come only from this app's schema. All archive values are bound parameters.
    columns = [row["name"] for row in conn.execute(f"PRAGMA table_info({table})")]
    for row in rows:
        accepted = [name for name in columns if name in row]
        conn.execute(
            f"INSERT INTO {table} ({','.join(accepted)}) VALUES ({','.join('?' for _ in accepted)})",
            tuple(row[name] for name in accepted),
        )


def _import_rows(
    conn: sqlite3.Connection, project: dict[str, Any], snapshot: dict[str, Any], *, duplicate: bool,
) -> None:
    project_id = project["id"]
    previous = snapshot["project"]
    conn.execute("UPDATE projects SET description=? WHERE id=?", (previous["description"], project_id))
    project["description"] = previous["description"]
    if duplicate:
        conn.execute("DELETE FROM project_dictionaries WHERE project_id=?", (project_id,))
        conn.execute(
            "INSERT INTO project_dictionaries (project_id,dictionary_id,sort_order) "
            "SELECT ?,dictionary_id,sort_order FROM project_dictionaries WHERE project_id=?",
            (project_id, previous["id"]),
        )
    dictionaries = snapshot["dictionaries"]
    if len(dictionaries) > 1:
        raise ValueError("more than one project dictionary")
    dictionary_ids = {row["id"]: project_id for row in dictionaries}
    if dictionaries:
        dictionary = dictionaries[0]
        conn.execute("UPDATE dictionaries SET name=?,sort_order=? WHERE id=?",
                     (dictionary["name"], dictionary["sort_order"], project_id))
    entry_ids = {row["id"]: new_id() for row in snapshot["entries"]}
    line_ids = {row["id"]: new_id() for row in snapshot["lines"]}
    take_ids = {row["id"]: new_id() for row in snapshot["takes"]}
    _insert(conn, "dictionary_entries", [
        dict(row, id=entry_ids[row["id"]], dictionary_id=dictionary_ids[row["dictionary_id"]])
        for row in snapshot["entries"]
    ])

    def line(row: dict[str, Any]) -> dict[str, Any]:
        excludes = [
            entry_ids.get(entry, entry) for entry in loads_json(row.get("dict_excludes_json"), [])
            if duplicate or entry in entry_ids
        ]
        adopted = take_ids.get(row.get("adopted_take_id"))
        return dict(row, id=line_ids[row["id"]], project_id=project_id, origin="app", in_source=0,
                    sheet_row_hint=None, adopted_take_id=adopted, dict_excludes_json=dumps_json(excludes),
                    stale_ack_fingerprint=row.get("stale_ack_fingerprint") if adopted else None)

    _insert(conn, "lines", [line(row) for row in snapshot["lines"]])
    _insert(conn, "takes", [
        dict(row, id=take_ids[row["id"]], line_id=line_ids[row["line_id"]], job_id=None, task_id=None,
             file_rel_path=f'projects/{project["folder_name"]}/{_take_member(row, previous["folder_name"])}')
        for row in snapshot["takes"]
    ])


_ARCHIVE_ERRORS = (BadZipFile, OSError, ValueError, KeyError, TypeError, sqlite3.Error, RuntimeError, NotImplementedError)


class ProjectArchive:
    def __init__(self, db: Database, paths: AppPaths) -> None:
        self.db, self.paths = db, paths

    def duplicate(self, project_id: str, *, copy_takes: bool) -> dict[str, Any]:
        def copy(member: str, stage: Path, snapshot: dict[str, Any]) -> None:
            source = safe_join(self.paths.projects_dir, snapshot["project"]["folder_name"], *member.split("/"))
            target = stage / member
            target.parent.mkdir(exist_ok=True)
            shutil.copyfile(source, target)

        try:
            return self._create(copy, project_id=project_id, copy_takes=copy_takes)
        except _ARCHIVE_ERRORS as exc:
            raise AppError("archive_invalid", status=422) from exc

    def export(self, project_id: str, directory: Path) -> Path:
        try:
            with self.db.transaction() as conn:
                snapshot = _snapshot(conn, project_id, True)
                project = snapshot["project"]
                # A portable archive retains common dictionary choices only in a same-app duplicate.
                stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", project["name"]).strip(" .")[:60] or "project"
                with new_zip(directory, stem) as (destination, zipped):
                    zipped.writestr("project.json", dumps_json(snapshot))
                    for take in snapshot["takes"]:
                        member = _take_member(take, project["folder_name"])
                        if not take["file_deleted_at"]:
                            source = safe_join(self.paths.projects_dir, project["folder_name"], *member.split("/"))
                            zipped.write(source, member)
            return destination
        except _ARCHIVE_ERRORS as exc:
            raise AppError("archive_invalid", status=422) from exc

    def import_zip(self, path: Path) -> dict[str, Any]:
        try:
            with ZipFile(path) as zipped:
                members = zip_members(zipped)
                snapshot = read_manifest(zipped, "project.json")
                version = snapshot["db_version"]
                if type(version) is not int or version < 1:
                    raise ValueError("invalid database version")
                if version > latest_version():
                    raise AppError("archive_too_new", status=422)
                expected = {
                    _take_member(row, snapshot["project"]["folder_name"])
                    for row in snapshot["takes"] if not row["file_deleted_at"]
                }
                if members.keys() != expected | {"project.json"}:
                    raise ValueError("ZIP take files differ from the manifest")
                return self._create(lambda member, stage, _: extract_member(zipped, members[member], stage),
                                    snapshot=snapshot)
        except _ARCHIVE_ERRORS as exc:
            raise AppError("archive_invalid", status=422) from exc

    def _create(
        self, copy: Callable[[str, Path, dict[str, Any]], None], *,
        snapshot: dict[str, Any] | None = None, project_id: str | None = None, copy_takes: bool = False,
    ) -> dict[str, Any]:
        installed = None
        with TemporaryDirectory(dir=self.paths.projects_dir, prefix=".project-") as work:
            stage = Path(work) / "incoming"
            stage.mkdir()
            try:
                with self.db.transaction() as conn:
                    duplicate = project_id is not None
                    if project_id is not None:
                        snapshot = _snapshot(conn, project_id, copy_takes)
                    assert snapshot is not None
                    previous = snapshot["project"]
                    name = _name(conn, previous["name"], duplicate=duplicate)
                    project = repo.create_project(conn, name)
                    folder = safe_join(self.paths.projects_dir, project["folder_name"])
                    used = {item.name.casefold() for item in self.paths.projects_dir.iterdir()}
                    used.update(row[0].casefold() for row in conn.execute(
                        "SELECT folder_name FROM projects WHERE id<>?", (project["id"],),
                    ))
                    if folder.name.casefold() in used:
                        # An orphaned folder can contain audio. Keep it and allocate a fresh name.
                        folder = safe_join(self.paths.projects_dir, f'{folder.name}_{project["id"][:12]}')
                        if folder.name.casefold() in used:
                            raise FileExistsError(folder)
                        conn.execute("UPDATE projects SET folder_name=? WHERE id=?", (folder.name, project["id"]))
                        project["folder_name"] = folder.name
                    for take in snapshot["takes"]:
                        member = _take_member(take, previous["folder_name"])
                        safe_join(folder, *member.split("/"))
                        if not take["file_deleted_at"]:
                            copy(member, stage, snapshot)
                    _import_rows(conn, project, snapshot, duplicate=duplicate)
                    if folder.exists() or not is_within(folder, self.paths.projects_dir):
                        raise FileExistsError(folder)
                    installed = stage.rename(folder)
            except BaseException:
                if installed is not None:
                    installed.rename(stage)
                raise
        return project
