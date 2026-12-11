"""Full backup, startup restoration, and rotating SQLite snapshots."""
from __future__ import annotations

import json
import logging
import re
import shutil
import sqlite3
import threading
from collections.abc import Callable
from contextlib import closing
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from zipfile import BadZipFile, ZipFile

from app.core.config import APP_VERSION, DB_FILE_NAME, LEGACY_DB_FILE_NAMES, AppPaths
from app.core.errors import AppError
from app.core.security import is_within
from app.db.database import Database, dumps_json, utc_now_iso
from app.db.migrations import latest_version, migrate
from app.services.archive_files import (
    extract_member,
    member_path,
    new_zip,
    read_manifest,
    temporary_file,
    timestamp,
    write_json,
    zip_members,
)

log = logging.getLogger(__name__)
_DIRS = ("projects", "characters", "dictionaries", "config")
_RESTORE_ENTRIES = (DB_FILE_NAME, f"{DB_FILE_NAME}-wal", f"{DB_FILE_NAME}-shm", *_DIRS)
_BACKUP_NAME = re.compile(r"GochamazeVox-backup(?:-\d+)?_\d{8}_\d{6}\.zip")
_DAILY_NAME = re.compile(r"GochamazeVox-daily_(\d{8})\.sqlite3")
_ARCHIVE_ERRORS = (AppError, BadZipFile, OSError, ValueError, TypeError, KeyError, sqlite3.Error, RuntimeError)


class _NotFullBackup(ValueError):
    pass


def _linked(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def _backup_sources(paths: AppPaths) -> tuple[list[Path], list[Path]]:
    directories = []
    files = []
    for name in _DIRS:
        folder = paths.data_dir / name
        if not folder.exists() and not _linked(folder):
            continue
        if _linked(folder) or not folder.is_dir():
            raise ValueError("invalid backup folder")
        for directory, subdirs, names in folder.walk(on_error=_raise):
            directories.append(directory)
            for item in [directory, *(directory / part for part in subdirs + names)]:
                if _linked(item) or not is_within(item, paths.data_dir):
                    raise ValueError("linked paths in backed-up folders")
                member_path(item.relative_to(paths.data_dir).as_posix())
            for part in names:
                path = directory / part
                if not path.is_file():
                    raise ValueError("unsupported backup file")
                files.append(path)
    return sorted(directories), sorted(files)


def _raise(error: OSError) -> None:
    raise error


def _stamp(path: Path) -> str:
    details = path.stat()
    return f"{details.st_size}:{details.st_mtime_ns}:{details.st_ctime_ns}:{details.st_ino}"


def _info(path: Path) -> dict[str, Any]:
    if _linked(path):
        raise ValueError("linked archive")
    with ZipFile(path) as zipped:
        names = zipped.namelist()
        if "backup.json" not in names and "project.json" in names:
            raise _NotFullBackup
        manifest = read_manifest(zipped, "backup.json")
    datetime.fromisoformat(manifest["created_at"])
    for key in ("projects", "takes", "db_version"):
        if type(manifest[key]) is not int or manifest[key] < 0:
            raise ValueError("invalid backup metadata")
    return {
        "name": path.name, "path": str(path), "size": path.stat().st_size, "token": _stamp(path),
        **{key: manifest[key] for key in ("created_at", "projects", "takes", "app_version", "db_version")},
    }


def backup_directory(paths: AppPaths, configured: str) -> Path:
    directory = paths.backup_destination(configured)
    if any(is_within(directory, paths.data_dir / name) for name in _DIRS):
        raise AppError("backup_directory_inside_data", status=422)
    return directory


class BackupService:
    def __init__(self, paths: AppPaths, db: Database) -> None:
        self.paths, self.db = paths, db
        self.create_lock = threading.Lock()
        self.restore_lock = threading.Lock()
        self.progress: dict[str, int] | None = None

    def estimate(self) -> int:
        try:
            with self.db.readonly() as conn:
                size = conn.execute("PRAGMA page_size").fetchone()[0] * conn.execute("PRAGMA page_count").fetchone()[0]
            _, files = _backup_sources(self.paths)
            return size + sum(path.stat().st_size for path in files)
        except (OSError, ValueError) as exc:
            raise AppError("backup_failed", status=422) from exc

    def create(self, directory: Path) -> dict[str, Any]:
        if not self.create_lock.acquire(blocking=False):
            raise AppError("backup_running", status=409)
        self.progress = {"done": 0, "total": 1}
        try:
            with temporary_file(self.paths.run_dir) as snapshot, self.db.transaction() as conn:
                self.db.backup_to(snapshot)
                directories, files = _backup_sources(self.paths)
                inputs = [(snapshot, DB_FILE_NAME), *(
                    (path, path.relative_to(self.paths.data_dir).as_posix()) for path in files
                )]
                total = sum(path.stat().st_size for path, _ in inputs)
                self.progress = {"done": 0, "total": total}
                manifest = {
                    "format": 1, "app_version": APP_VERSION, "created_at": utc_now_iso(),
                    "db_version": conn.execute("PRAGMA user_version").fetchone()[0],
                    "projects": conn.execute("SELECT COUNT(*) FROM projects WHERE deleted_at IS NULL").fetchone()[0],
                    "takes": conn.execute("SELECT COUNT(*) FROM takes").fetchone()[0],
                }
                with new_zip(directory, "GochamazeVox-backup") as (final, zipped):
                    zipped.writestr("backup.json", dumps_json(manifest))
                    for folder in directories:
                        zipped.mkdir(folder.relative_to(self.paths.data_dir).as_posix())
                    done = 0
                    for path, name in inputs:
                        with path.open("rb") as source, zipped.open(name, "w", force_zip64=True) as dest:
                            while chunk := source.read(1024 * 1024):
                                dest.write(chunk)
                                done += len(chunk)
                                self.progress = {"done": done, "total": total}
            return _info(final)
        except _ARCHIVE_ERRORS as exc:
            log.warning("Full backup failed", exc_info=True)
            raise AppError("backup_failed", status=422) from exc
        finally:
            self.progress = None
            self.create_lock.release()

    def list(self, directory: Path) -> dict[str, Any]:
        items = []
        if directory.is_dir():
            for path in directory.iterdir():
                if _BACKUP_NAME.fullmatch(path.name) and path.is_file() and not _linked(path):
                    try:
                        items.append(_info(path))
                    except _NotFullBackup:
                        continue
                    except _ARCHIVE_ERRORS:
                        # A damaged archive still belongs in the list so the user can remove it.
                        items.append({"name": path.name, "path": str(path), "size": path.stat().st_size,
                                      "token": _stamp(path), "invalid": True})
        pending = _pending(self.paths)
        result_path = self.paths.run_dir / "restore-result.json"
        result = _load(result_path).get("result") if result_path.is_file() else None
        return {"items": sorted(items, key=lambda item: (item.get("created_at", ""), item["name"]), reverse=True),
                "pending": Path(pending["path"]).name if pending else None, "result": result}

    def _path(self, directory: Path, name: str) -> Path:
        if not _BACKUP_NAME.fullmatch(name):
            raise AppError("not_found", status=404)
        path = directory / name
        if _linked(path) or not path.is_file():
            raise AppError("not_found", status=404)
        return path

    def delete(self, directory: Path, name: str, token: str) -> None:
        with self.restore_lock:
            path = self._path(directory, name)
            pending = _pending(self.paths)
            if pending and Path(pending["path"]) == path:
                raise AppError("backup_restore_pending", status=409)
            if token != _stamp(path):
                raise AppError("backup_changed", status=409)
            try:
                _info(path)
            except _NotFullBackup as exc:
                raise AppError("not_found", status=404) from exc
            except _ARCHIVE_ERRORS:
                pass  # The user can delete a damaged full backup, too.
            path.unlink()

    def reserve(self, directory: Path, name: str, token: str) -> None:
        with self.restore_lock:
            if _pending(self.paths):
                raise AppError("backup_restore_pending", status=409)
            path = self._path(directory, name)
            if token != _stamp(path):
                raise AppError("backup_changed", status=409)
            try:
                with ZipFile(path) as zipped:
                    _validate_backup(zipped)
            except AppError:
                raise
            except _ARCHIVE_ERRORS as exc:
                raise AppError("archive_invalid", status=422) from exc
            write_json(self.paths.run_dir / "restore-request.json", {"path": str(path), "token": token})

    def cancel(self) -> None:
        with self.restore_lock:
            (self.paths.run_dir / "restore-request.json").unlink(missing_ok=True)


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _pending(paths: AppPaths) -> dict[str, Any] | None:
    request = paths.run_dir / "restore-request.json"
    return _load(request) if request.is_file() else None


def _validate_backup(zipped: ZipFile) -> dict:
    members = zip_members(zipped)
    manifest = read_manifest(zipped, "backup.json")
    version = manifest["db_version"]
    if type(version) is not int or version < 1:
        raise ValueError("invalid database version")
    if version > latest_version():
        raise AppError("archive_too_new", status=422)
    # Backups made during 0.9 development keep the database under its earlier name.
    database = next((name for name in (DB_FILE_NAME, *LEGACY_DB_FILE_NAMES) if name in members), None)
    if database is None:
        raise ValueError("missing backup database")
    for item in zipped.infolist():
        parts = member_path(item.filename.removesuffix("/"))
        if parts[0] not in _DIRS and item.filename not in ("backup.json", database):
            raise ValueError("unexpected backup member")
        if parts[0] in _DIRS and len(parts) == 1 and not item.is_dir():
            raise ValueError("file used as backup directory")
    return members


def _restore_locations(paths: AppPaths, state: dict[str, Any]) -> tuple[Path, Path]:
    name = state["name"]
    if not re.fullmatch(r"\d{8}_\d{6}(?:-\d+)?", name):
        raise ValueError("invalid restore state")
    work = paths.run_dir / f"restore-{name}"
    saved = paths.pre_restore_dir / name
    if any(_linked(path) for path in (paths.run_dir, paths.backups_dir, paths.pre_restore_dir, work, saved)):
        raise ValueError("linked restore location")
    return work, saved


def _recover(paths: AppPaths, journal: Path, state: dict[str, Any]) -> None:
    """Rollback unfinished replacements before opening SQLite, including after a stopped process."""
    work, saved = _restore_locations(paths, state)
    incoming = work / "incoming"
    if not state["applied"]:
        for name in reversed(_RESTORE_ENTRIES):
            live = paths.data_dir / name
            old = saved / name
            staged = incoming / name
            if old.exists():
                if live.exists():
                    live.rename(staged)
                old.rename(live)
            elif name not in state["original"] and name in state["incoming"] and live.exists():
                live.rename(staged)
    shutil.rmtree(work, ignore_errors=True)
    _finish_restore(paths, journal, state["applied"])


def _finish_restore(paths: AppPaths, journal: Path, applied: bool) -> None:
    write_json(paths.run_dir / "restore-result.json", {"result": "restored" if applied else "failed"})
    (paths.run_dir / "restore-request.json").unlink(missing_ok=True)
    journal.unlink(missing_ok=True)


def _validate_database(incoming: Path, version: int) -> None:
    database = incoming / DB_FILE_NAME
    with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro&immutable=1", uri=True)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        if conn.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("invalid backup database")
        if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("broken references in backup database")
        if conn.execute("PRAGMA user_version").fetchone()[0] != version:
            raise ValueError("database version differs from manifest")
        for folder, in conn.execute("SELECT folder_name FROM projects"):
            if len(member_path(folder)) != 1:
                raise ValueError("invalid project folder")
        for sql, prefix in (
            ("SELECT file_rel_path FROM takes", "projects"),
            ("SELECT file_rel_path FROM ref_clips", "characters"),
            ("SELECT image_rel_path FROM characters UNION SELECT si_rel_path FROM characters "
             "UNION SELECT lora_rel_path FROM characters", "characters"),
        ):
            for value, in conn.execute(sql):
                if value and member_path(value)[0] != prefix:
                    raise ValueError("invalid path in backup database")


def apply_pending_restore(paths: AppPaths) -> None:
    journal = paths.run_dir / "restore-transaction.json"
    if journal.is_file():
        _recover(paths, journal, _load(journal))
        return
    if not (paths.run_dir / "restore-request.json").is_file():
        # The result belongs to the start right after a restore only (Q-12b): forget it on the next start.
        (paths.run_dir / "restore-result.json").unlink(missing_ok=True)
        return
    work = None
    try:
        request = _pending(paths)
        assert request is not None
        archive = Path(request["path"])
        if _linked(archive) or request["token"] != _stamp(archive):
            raise ValueError("backup changed after confirmation")
        name = timestamp()
        serial = 2
        while (paths.pre_restore_dir / name).exists() or (paths.run_dir / f"restore-{name}").exists():
            name = f"{timestamp()}-{serial}"
            serial += 1
        state: dict[str, Any] = {"name": name, "applied": False}
        work, saved = _restore_locations(paths, state)
        incoming = work / "incoming"
        incoming.mkdir(parents=True)
        with ZipFile(archive) as zipped:
            members = _validate_backup(zipped)
            for item in zipped.infolist():
                if item.is_dir():
                    folder = incoming.joinpath(*member_path(item.filename.removesuffix("/")))
                    folder.mkdir(parents=True, exist_ok=True)
            for member, item in members.items():
                if member != "backup.json":
                    extract_member(zipped, item, incoming)
            for legacy in LEGACY_DB_FILE_NAMES:
                if (incoming / legacy).is_file() and not (incoming / DB_FILE_NAME).exists():
                    (incoming / legacy).rename(incoming / DB_FILE_NAME)
            version = read_manifest(zipped, "backup.json")["db_version"]
            _validate_database(incoming, version)
        if version < latest_version():
            # A failed migration must leave the live database and audio untouched as well.
            migrate(Database(incoming / DB_FILE_NAME), work / "pre-migrate")
        if request["token"] != _stamp(archive):
            raise ValueError("backup changed during extraction")
        for name in _DIRS:
            (incoming / name).mkdir(exist_ok=True)
        for name in _RESTORE_ENTRIES:
            if _linked(paths.data_dir / name):
                raise ValueError("linked live data")
        saved.mkdir()
        state["original"] = [name for name in _RESTORE_ENTRIES if (paths.data_dir / name).exists()]
        state["incoming"] = [name for name in _RESTORE_ENTRIES if (incoming / name).exists()]
        write_json(journal, state)
        for name in state["original"]:
            (paths.data_dir / name).rename(saved / name)
        for name in state["incoming"]:
            (incoming / name).rename(paths.data_dir / name)
        write_json(journal, dict(state, applied=True))
    except _ARCHIVE_ERRORS:
        log.warning("Scheduled backup restore failed", exc_info=True)
        if journal.is_file():
            # If the filesystem also refuses rollback, leave the journal for the next start.
            _recover(paths, journal, _load(journal))
        else:
            if work is not None:
                shutil.rmtree(work, ignore_errors=True)
            _finish_restore(paths, journal, False)
    else:
        _recover(paths, journal, _load(journal))


def daily_backup(db: Database, paths: AppPaths, keep: int, today: date) -> None:
    folder = paths.daily_backups_dir
    destination = folder / f"GochamazeVox-daily_{today:%Y%m%d}.sqlite3"
    if not destination.exists():
        with TemporaryDirectory(dir=folder, prefix=".daily-") as temp:
            snapshot = db.backup_to(Path(temp) / DB_FILE_NAME)
            snapshot.rename(destination)
    dated = []
    for path in folder.iterdir():
        match = _DAILY_NAME.fullmatch(path.name)
        if not match or _linked(path) or not path.is_file():
            continue
        try:
            day = datetime.strptime(match[1], "%Y%m%d").date()
        except ValueError:
            continue
        dated.append((day, path))
    for _, path in sorted(dated, reverse=True)[keep:]:
        path.unlink()


class DailyBackups:
    def __init__(self, db: Database, paths: AppPaths, keep: Callable[[], int]) -> None:
        self.db, self.paths, self.keep = db, paths, keep
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._watch, name="daily-backup", daemon=True)
        self.last: tuple[date, int] | None = None

    def _check(self) -> None:
        today = date.today()
        try:
            keep = self.keep()
            if self.last != (today, keep):
                daily_backup(self.db, self.paths, keep, today)
                self.last = today, keep
        except (OSError, sqlite3.Error):
            log.warning("Daily backup failed", exc_info=True)

    def _watch(self) -> None:
        while not self.stop.wait(30):
            self._check()

    def __enter__(self) -> None:
        self._check()
        self.thread.start()

    def __exit__(self, *_: Any) -> None:
        self.stop.set()
        self.thread.join()
