"""診断と整理 (docs/STAGE6.md CO-1; decisions I11 to I15): folder usage, a read-only integrity check,
clearing the cache, the end of the log, and a diagnostics report for asking for help.

Nothing here deletes the user's takes, reference audio, backups or exports. Clearing the cache only
removes what this app put in ``cache\\`` itself, and only entries that are old enough not to be in use.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from app.core.config import APP_VERSION, AppPaths
from app.core.errors import AppError
from app.core.security import is_within
from app.db.database import Database
from app.db.migrations import latest_version
from app.domain.audio_io import (
    AudioCodecError,
    encode_wav_to_mp3,
    ensure_ffmpeg,
    estimate_mp3_bytes,
    probe_ffmpeg,
)
from app.domain.filenames import with_suffix
from app.services import outputs
from app.services.env_service import check_environment
from app.services.settings_service import SettingsService

USAGE_FOLDERS = ("projects", "characters", "trials", "exports", "cache", "logs", "backups")
CACHE_MIN_AGE_SEC = 3600  # an import may be unpacking into cache\ right now: leave recent entries alone
MAX_EXAMPLES = 20
LOG_FILE = "backend.log"


class ConvertMp3Request(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str | None = None
    keep_adopted_wav: bool = True
    bitrate_kbps: Literal[128, 192] | None = None


def _is_temp_audio_name(name: str) -> bool:
    lower = name.lower()
    return name.startswith(".") or ".part." in lower or lower.endswith(".raw.wav")


def folder_size(path: Path) -> tuple[int, int]:
    """(bytes, files) under ``path``, without following links."""
    total = files = 0
    stack = [path]
    while stack:
        try:
            entries = list(os.scandir(stack.pop()))
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    stack.append(Path(entry.path))
                elif entry.is_file(follow_symlinks=False):
                    total += entry.stat(follow_symlinks=False).st_size
                    files += 1
            except OSError:
                continue
    return total, files


class DiagnosticsService:
    def __init__(self, db: Database, paths: AppPaths, settings: SettingsService, generation: Any = None) -> None:
        self.db = db
        self.paths = paths
        self.settings = settings
        self.generation = generation

    def usage(self) -> dict[str, Any]:
        folders = []
        for name in USAGE_FOLDERS:
            size, files = folder_size(self.paths.data_dir / name)
            folders.append({"name": name, "bytes": size, "files": files})
        db_bytes = self.paths.db_path.stat().st_size if self.paths.db_path.is_file() else 0
        return {"data_dir": str(self.paths.data_dir), "db_bytes": db_bytes, "folders": folders,
                "total_bytes": db_bytes + sum(f["bytes"] for f in folders)}

    def integrity(self) -> dict[str, Any]:
        """Read-only. Lists what does not match between the database and the files; fixes nothing."""
        data = self.paths.data_dir
        missing_takes: list[dict[str, str]] = []
        missing_clips: list[dict[str, str]] = []
        broken_adoptions = 0
        known: set[str] = set()
        with self.db.readonly() as conn:
            for row in conn.execute(
                "SELECT t.file_rel_path, p.name AS project FROM takes t JOIN lines l ON l.id = t.line_id "
                "JOIN projects p ON p.id = l.project_id WHERE t.file_deleted_at IS NULL"
            ):
                known.add(os.path.normcase(str((data / row["file_rel_path"]).resolve())))
                if not (data / row["file_rel_path"]).is_file():
                    missing_takes.append({"project": row["project"], "file": Path(row["file_rel_path"]).name})
            for row in conn.execute(
                "SELECT rc.file_rel_path, c.display_name AS speaker FROM ref_clips rc "
                "JOIN ref_sets rs ON rs.id = rc.ref_set_id JOIN characters c ON c.id = rs.character_id"
            ):
                if not (data / row["file_rel_path"]).is_file():
                    missing_clips.append({"speaker": row["speaker"], "file": Path(row["file_rel_path"]).name})
            broken_adoptions = conn.execute(
                "SELECT COUNT(*) FROM lines l LEFT JOIN takes t ON t.id = l.adopted_take_id "
                "WHERE l.adopted_take_id IS NOT NULL AND l.deleted_at IS NULL "
                "AND (t.id IS NULL OR t.file_deleted_at IS NOT NULL)"
            ).fetchone()[0]
            folders = [r[0] for r in conn.execute("SELECT folder_name FROM projects")]
        unknown_files = unknown_bytes = 0
        for folder in folders:
            takes = self.paths.projects_dir / folder / "takes"
            if not takes.is_dir():
                continue
            for path in takes.iterdir():
                if not path.is_file() or path.is_symlink():
                    continue
                if path.suffix.lower() not in (".wav", ".mp3") or _is_temp_audio_name(path.name):
                    continue
                if os.path.normcase(str(path.resolve())) not in known:
                    unknown_files += 1
                    unknown_bytes += path.stat().st_size
        return {
            "missing_takes": len(missing_takes), "missing_take_examples": missing_takes[:MAX_EXAMPLES],
            "missing_clips": len(missing_clips), "missing_clip_examples": missing_clips[:MAX_EXAMPLES],
            "broken_adoptions": int(broken_adoptions),
            "unknown_files": unknown_files, "unknown_bytes": unknown_bytes,
            "ok": not (missing_takes or missing_clips or broken_adoptions),
        }

    def clear_cache(self) -> dict[str, Any]:
        cache = self.paths.cache_dir
        freed = removed = kept = 0
        now = time.time()
        if cache.is_dir():
            for entry in cache.iterdir():
                try:
                    if entry.is_symlink() or now - entry.stat().st_mtime < CACHE_MIN_AGE_SEC:
                        kept += 1
                        continue
                    size = folder_size(entry)[0] if entry.is_dir() else entry.stat().st_size
                    if entry.is_dir():
                        shutil.rmtree(entry)
                    else:
                        entry.unlink()
                    freed += size
                    removed += 1
                except OSError:
                    kept += 1
        return {"freed_bytes": freed, "removed": removed, "kept": kept}

    def log_tail(self, lines: int = 200) -> dict[str, Any]:
        path = self.paths.logs_dir / LOG_FILE
        if not path.is_file():
            return {"lines": []}
        with path.open("rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 256_000))
            text = f.read().decode("utf-8", errors="replace")
        return {"lines": text.splitlines()[-lines:]}

    def report(self) -> dict[str, Any]:
        """Write a plain-text report into logs\\ for asking for help. No tokens or secrets: settings only."""
        settings = self.settings.get_all()
        body = {
            "app": {"version": APP_VERSION, "db_version": self.db.user_version(), "latest_db_version": latest_version()},
            "system": {"os": platform.platform(), "python": sys.version.split()[0]},
            "environment": check_environment(settings),
            "settings": settings,
            "usage": self.usage(),
            "integrity": self.integrity(),
        }
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.paths.logs_dir.mkdir(parents=True, exist_ok=True)
        path = self.paths.logs_dir / f"GochamazeVox-diagnostics_{stamp}.txt"
        tail = "\n".join(self.log_tail(300)["lines"])
        with path.open("x", encoding="utf-8", newline="\n") as f:
            f.write("GochamazeVox diagnostics\n\n")
            f.write(json.dumps(body, ensure_ascii=False, indent=2))
            f.write("\n\n--- backend.log (last lines) ---\n")
            f.write(tail)
            f.write("\n")
        outputs.remember(path)
        return {"path": str(path)}

    def _wav_take_candidates(self, project_id: str | None) -> list[dict[str, Any]]:
        with self.db.readonly() as conn:
            if project_id:
                exists = conn.execute(
                    "SELECT 1 FROM projects WHERE id = ? AND deleted_at IS NULL", (project_id,),
                ).fetchone()
                if exists is None:
                    raise AppError("not_found", status=404, params={"what": "project"})
                rows = conn.execute(
                    "SELECT t.id, t.line_id, t.file_rel_path, t.duration_sec, l.adopted_take_id "
                    "FROM takes t JOIN lines l ON l.id = t.line_id JOIN projects p ON p.id = l.project_id "
                    "WHERE p.deleted_at IS NULL AND p.id = ? AND t.file_deleted_at IS NULL "
                    "ORDER BY l.order_value, t.take_no, t.id",
                    (project_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT t.id, t.line_id, t.file_rel_path, t.duration_sec, l.adopted_take_id "
                    "FROM takes t JOIN lines l ON l.id = t.line_id JOIN projects p ON p.id = l.project_id "
                    "WHERE p.deleted_at IS NULL AND t.file_deleted_at IS NULL "
                    "ORDER BY p.created_at, l.order_value, t.take_no, t.id",
                ).fetchall()
        candidates: list[dict[str, Any]] = []
        for row in rows:
            rel = row["file_rel_path"]
            if Path(rel).suffix.lower() != ".wav":
                continue
            wav_path = (self.paths.data_dir / rel).resolve()
            if not is_within(wav_path, self.paths.data_dir) or not wav_path.is_file():
                continue
            candidates.append({
                "id": row["id"],
                "line_id": row["line_id"],
                "file_rel_path": rel,
                "duration_sec": float(row["duration_sec"]),
                "adopted": row["adopted_take_id"] == row["id"],
                "wav_path": wav_path,
            })
        return candidates

    def preview_convert_mp3(self, body: ConvertMp3Request) -> dict[str, Any]:
        settings = self.settings.get_all()
        bitrate = int(body.bitrate_kbps if body.bitrate_kbps is not None else settings.get("take_mp3_bitrate_kbps", 192))
        ffmpeg_available = bool(probe_ffmpeg(settings.get("ffmpeg_path", ""))["available"])
        candidates = self._wav_take_candidates(body.project_id)
        wav_count = skipped_adopted_count = current_bytes = estimated_mp3_bytes = 0
        for item in candidates:
            try:
                st_size = item["wav_path"].stat().st_size
            except OSError:
                continue
            if body.keep_adopted_wav and item["adopted"]:
                skipped_adopted_count += 1
                continue
            wav_count += 1
            current_bytes += st_size
            estimated_mp3_bytes += min(st_size, estimate_mp3_bytes(item["duration_sec"], bitrate))
        return {
            "ffmpeg_available": ffmpeg_available,
            "bitrate_kbps": bitrate,
            "wav_count": wav_count,
            "skipped_adopted_count": skipped_adopted_count,
            "current_bytes": current_bytes,
            "estimated_mp3_bytes": estimated_mp3_bytes,
            "estimated_saved_bytes": max(0, current_bytes - estimated_mp3_bytes),
        }

    def convert_mp3(self, body: ConvertMp3Request) -> dict[str, Any]:
        if self.generation is not None and self.generation.status().get("current") is not None:
            raise AppError("generation_running", status=409)
        settings = self.settings.get_all()
        bitrate = int(body.bitrate_kbps if body.bitrate_kbps is not None else settings.get("take_mp3_bitrate_kbps", 192))
        ffmpeg_path = settings.get("ffmpeg_path", "")
        try:
            ensure_ffmpeg(ffmpeg_path)
        except AudioCodecError as exc:
            raise AppError("ffmpeg_not_found", status=409) from exc
        candidates = self._wav_take_candidates(body.project_id)
        with self.db.readonly() as conn:
            used = {r[0] for r in conn.execute("SELECT file_rel_path FROM takes")}
        converted_count = skipped_adopted_count = before_bytes = after_bytes = 0
        data_root = self.paths.data_dir.resolve()
        for item in candidates:
            if body.keep_adopted_wav and item["adopted"]:
                skipped_adopted_count += 1
                continue
            wav_path: Path = item["wav_path"]
            try:
                if not wav_path.is_file():
                    continue
                wav_size = wav_path.stat().st_size
            except OSError:
                continue
            folder = wav_path.parent
            rel_folder = folder.relative_to(data_root).as_posix()
            base_name = wav_path.with_suffix(".mp3").name
            mp3_name, n = base_name, 2
            while (folder / mp3_name).exists() or f"{rel_folder}/{mp3_name}" in used:
                mp3_name, n = with_suffix(base_name, n), n + 1
            mp3_path = folder / mp3_name
            new_rel_path = f"{rel_folder}/{mp3_name}"
            try:
                encode_wav_to_mp3(wav_path, mp3_path, bitrate_kbps=bitrate, ffmpeg_path=ffmpeg_path)
                mp3_size = mp3_path.stat().st_size
            except AudioCodecError as exc:
                mp3_path.unlink(missing_ok=True)
                raise AppError(exc.code, status=409) from exc
            sql = "UPDATE takes SET file_rel_path = ? WHERE id = ? AND file_rel_path = ? AND file_deleted_at IS NULL"
            if body.keep_adopted_wav:
                sql += (
                    " AND NOT EXISTS ("
                    "SELECT 1 FROM lines l WHERE l.id = takes.line_id AND l.adopted_take_id = takes.id)"
                )
            try:
                with self.db.transaction() as conn:
                    changed = conn.execute(sql, (new_rel_path, item["id"], item["file_rel_path"])).rowcount
            except sqlite3.IntegrityError:
                changed = 0
            if changed == 0:
                mp3_path.unlink(missing_ok=True)
                if body.keep_adopted_wav:
                    with self.db.readonly() as conn:
                        now_adopted = conn.execute(
                            "SELECT 1 FROM takes t JOIN lines l ON l.id = t.line_id "
                            "WHERE t.id = ? AND t.file_deleted_at IS NULL AND l.adopted_take_id = t.id",
                            (item["id"],),
                        ).fetchone()
                    if now_adopted is not None:
                        skipped_adopted_count += 1
                continue
            used.discard(item["file_rel_path"])
            used.add(new_rel_path)
            wav_path.unlink(missing_ok=True)
            (self.paths.cache_dir / "waveforms" / f"{item['id']}.json").unlink(missing_ok=True)
            converted_count += 1
            before_bytes += wav_size
            after_bytes += mp3_size
        return {
            "converted_count": converted_count,
            "skipped_adopted_count": skipped_adopted_count,
            "before_bytes": before_bytes,
            "after_bytes": after_bytes,
            "saved_bytes": max(0, before_bytes - after_bytes),
        }
