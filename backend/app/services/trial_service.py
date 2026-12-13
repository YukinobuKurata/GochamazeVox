"""Trial voices and dictionary try-reads (stage 5a K-1; docs/ARCHITECTURE.md "試し生成").

A trial is a short sample made outside any script line: from a registered speaker's settings (or an
unregistered voice), with the dictionaries applied. It runs through the same generation queue and the
same runners as script lines (this PC or Google Colab), but it is put at the front of the queue and its
audio goes to ``data/trials`` instead of a project's take folder. ``trials`` rows are not takes: they
have no rating and no line, and the cache cleanup may delete them.
"""
from __future__ import annotations

import shutil
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import AppPaths
from app.core.errors import AppError
from app.db.database import Database, dumps_json, loads_json, new_id, utc_now_iso
from app.domain.dictionary import Entry, Matcher, Reading
from app.domain.filenames import with_suffix
from app.services import repo
from app.services.dictionary_service import ProjectReading

MAX_TRIAL_TAKES = 4
MAX_TRIAL_TEXT = 500


class TrialRequest(BaseModel):
    """What to try. ``speaker`` is the script name of the voice; a registered speaker is found by it
    (or by ``character_id``). ``dictionary_id`` (try-read) applies only that dictionary; otherwise the
    dictionaries of ``project_id`` (and the speaker's own dictionary) apply."""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["trial", "try_read"] = "trial"
    character_id: str | None = None
    speaker: str = Field(default="", max_length=100)
    text: str = Field(min_length=1, max_length=MAX_TRIAL_TEXT)
    reading: str = Field(default="", max_length=MAX_TRIAL_TEXT)
    style_caption: str = Field(default="", max_length=1000)
    ref_set_name: str = Field(default="", max_length=200)
    voice_caption: str = Field(default="", max_length=1000)
    speed: float | None = Field(default=None, ge=0.5, le=2.0)
    seed: int | None = Field(default=None, ge=0, lt=2**62)
    cfg_override: dict[str, float] = Field(default_factory=dict)
    count: int = Field(default=1, ge=1, le=MAX_TRIAL_TAKES)
    project_id: str | None = None
    dictionary_id: str | None = None
    use_dictionaries: bool = True
    location: str | None = None


@dataclass
class TrialContext:
    """What the generation queue needs to run a trial job (the trial's stand-in for a line context)."""

    job: dict[str, Any]
    request: dict[str, Any]
    line: dict[str, Any]  # a line-shaped dict for repo.line_input and the dictionary
    spoken: Reading
    character: Any


def line_shape(request: dict[str, Any], speaker: str) -> dict[str, Any]:
    return {
        "speaker": speaker,
        "text": request.get("text", ""),
        "reading": request.get("reading", ""),
        "voice_caption": request.get("voice_caption", ""),
        "ref_set_name": request.get("ref_set_name", ""),
        "style_caption": request.get("style_caption", ""),
        "speed": request.get("speed"),
        "seed": request.get("seed"),
        "cfg_override_json": dumps_json(request.get("cfg_override") or {}),
        "dict_enabled": 1 if request.get("use_dictionaries", True) else 0,
        "dict_on_reading": 1,
        "dict_excludes_json": "[]",
    }


def _speaker_name(conn: sqlite3.Connection, request: dict[str, Any]) -> str:
    if request.get("character_id"):
        row = conn.execute(
            "SELECT display_name FROM characters WHERE id = ? AND deleted_at IS NULL", (request["character_id"],)
        ).fetchone()
        if row is None:
            raise AppError("not_found", status=404, params={"what": "character"})
        return str(row["display_name"]).strip()
    return str(request.get("speaker") or "").strip()


def trial_context(conn: sqlite3.Connection, job: dict[str, Any], data_dir: Path) -> TrialContext:
    request = loads_json(job["options_json"], {}).get("trial") or {}
    speaker = _speaker_name(conn, request)
    line = line_shape(request, speaker)
    if request.get("dictionary_id"):
        rows = conn.execute(
            "SELECT * FROM dictionary_entries WHERE dictionary_id = ? ORDER BY sort_order, id", (request["dictionary_id"],)
        ).fetchall()
        entries = [Entry(r["id"], r["surface"], r["reading"], r["match_mode"], bool(r["enabled"])) for r in rows]
        source = (line["reading"] or line["text"]).strip()
        spoken = Matcher(entries).apply(source) if line["dict_enabled"] else Matcher(()).apply(source)
    else:
        spoken = ProjectReading(conn, request.get("project_id") or "").apply(line)
    return TrialContext(
        job=job, request=request, line=line, spoken=spoken,
        character=repo.find_character(conn, speaker, data_dir),
    )


def trial_file_names(job_id: str, first_index: int, count: int, folder: Path, *, ext: str = ".wav") -> list[str]:
    suffix = ".mp3" if ext.lower().lstrip(".") == "mp3" else ".wav"
    names = []
    for i in range(count):
        base = f"trial_{job_id[:12]}_{first_index + i + 1:02d}{suffix}"
        name, n = base, 2
        while (folder / name).exists() or name in names:
            name, n = with_suffix(base, n), n + 1
        names.append(name)
    return names


def record_trials(
    conn: sqlite3.Connection, paths: AppPaths, ctx: TrialContext, files: list[tuple[Path, int, float, int]],
    conditions: dict[str, Any],
) -> list[str]:
    """Store finished trial audio. ``files``: (path inside data/trials, seed, seconds, sample rate)."""
    now = utc_now_iso()
    ids = []
    for path, seed, seconds, rate in files:
        trial_id = new_id()
        conn.execute(
            "INSERT INTO trials (id, job_id, kind, character_id, dictionary_id, project_id, input_json, sent_text, "
            "file_rel_path, duration_sec, sample_rate, seed, conditions_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                trial_id, ctx.job["id"], ctx.job["kind"], ctx.request.get("character_id"), ctx.request.get("dictionary_id"),
                ctx.request.get("project_id"), dumps_json(ctx.request), ctx.spoken.text,
                path.resolve().relative_to(paths.data_dir.resolve()).as_posix(), round(float(seconds), 3), int(rate),
                int(seed), dumps_json(conditions), now,
            ),
        )
        ids.append(trial_id)
    return ids


def copy_into_trials(paths: AppPaths, sources: list[Path], names: list[str]) -> list[Path]:
    """Copy staged audio (Colab) into data/trials under the planned names."""
    paths.trials_dir.mkdir(parents=True, exist_ok=True)
    copied = []
    for src, name in zip(sources, names, strict=True):
        target = paths.trials_dir / name
        shutil.copy2(src, target)
        copied.append(target)
    return copied


class TrialService:
    def __init__(self, db: Database, paths: AppPaths, generation: Any) -> None:
        self.db = db
        self.paths = paths
        self.generation = generation

    def create(self, body: TrialRequest) -> dict[str, Any]:
        request = body.model_dump()
        with self.db.readonly() as conn:
            if request["character_id"]:
                _speaker_name(conn, request)  # 404 when it does not exist
            if request["project_id"] and conn.execute(
                "SELECT 1 FROM projects WHERE id = ? AND deleted_at IS NULL", (request["project_id"],)
            ).fetchone() is None:
                raise AppError("not_found", status=404, params={"what": "project"})
            if request["dictionary_id"] and conn.execute(
                "SELECT 1 FROM dictionaries WHERE id = ?", (request["dictionary_id"],)
            ).fetchone() is None:
                raise AppError("not_found", status=404, params={"what": "dictionary"})
        location = request.pop("location")
        count = request.pop("count")
        job_id = self.generation.enqueue_trial(request, count, location=location)
        return {"job_id": job_id}

    def list(
        self, *, kind: str | None = None, character_id: str | None = None, dictionary_id: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        where, args = [], []
        for column, value in (("kind", kind), ("character_id", character_id), ("dictionary_id", dictionary_id)):
            if value:
                where.append(f"t.{column} = ?")
                args.append(value)
        sql = (
            "SELECT t.* FROM trials t " + (f"WHERE {' AND '.join(where)} " if where else "")
            + "ORDER BY t.created_at DESC, t.rowid DESC LIMIT ?"
        )
        with self.db.readonly() as conn:
            rows = conn.execute(sql, (*args, max(1, min(int(limit), 500)))).fetchall()
        return [self._public(r) for r in rows]

    def jobs(self) -> list[dict[str, Any]]:
        """Trial jobs that are waiting, running or failed (for a spinner and an error on the trial column)."""
        with self.db.readonly() as conn:
            rows = conn.execute(
                "SELECT id, kind, status, requested_count, done_count, error_code, options_json, created_at "
                "FROM generation_jobs WHERE kind IN ('trial', 'try_read') AND status IN ('queued', 'running', 'paused', 'failed') "
                "ORDER BY created_at DESC LIMIT 20"
            ).fetchall()
        out = []
        for r in rows:
            trial = loads_json(r["options_json"], {}).get("trial") or {}
            out.append({
                "job_id": r["id"], "kind": r["kind"], "status": r["status"], "requested": r["requested_count"],
                "done": r["done_count"], "error_code": r["error_code"], "created_at": r["created_at"],
                "character_id": trial.get("character_id"), "dictionary_id": trial.get("dictionary_id"),
            })
        return out

    def audio_path(self, trial_id: str) -> Path:
        with self.db.readonly() as conn:
            row = conn.execute("SELECT file_rel_path FROM trials WHERE id = ?", (trial_id,)).fetchone()
        if row is None:
            raise AppError("not_found", status=404, params={"what": "trial"})
        path = (self.paths.data_dir / row["file_rel_path"]).resolve()
        if not path.is_relative_to(self.paths.trials_dir.resolve()) or not path.is_file():
            raise AppError("not_found", status=404, params={"what": "trial"})
        return path

    def delete(self, trial_id: str) -> None:
        path = self.audio_path_or_none(trial_id)
        with self.db.transaction() as conn:
            if not conn.execute("DELETE FROM trials WHERE id = ?", (trial_id,)).rowcount:
                raise AppError("not_found", status=404, params={"what": "trial"})
        if path is not None:
            path.unlink(missing_ok=True)

    def delete_all(self, *, kind: str | None = None, character_id: str | None = None, dictionary_id: str | None = None) -> int:
        rows = self.list(kind=kind, character_id=character_id, dictionary_id=dictionary_id, limit=500)
        for row in rows:
            self.delete(row["id"])
        for job in self.jobs():
            if job["status"] == "failed" and all(
                not want or job[key] == want
                for key, want in (("kind", kind), ("character_id", character_id), ("dictionary_id", dictionary_id))
            ):
                self.dismiss_job(job["job_id"])
        return len(rows)

    def dismiss_job(self, job_id: str) -> None:
        """Hide a failed trial job from ``jobs()`` (the screen's "close" on its error). Its record stays,
        marked canceled, because finished trials of the same job may still point at it."""
        with self.db.transaction() as conn:
            changed = conn.execute(
                "UPDATE generation_jobs SET status = 'canceled' "
                "WHERE id = ? AND kind IN ('trial', 'try_read') AND status = 'failed'", (job_id,)
            ).rowcount
        if not changed:
            raise AppError("not_found", status=404, params={"what": "trial_job"})

    def audio_path_or_none(self, trial_id: str) -> Path | None:
        try:
            return self.audio_path(trial_id)
        except AppError:
            return None

    @staticmethod
    def _public(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"], "job_id": row["job_id"], "kind": row["kind"], "character_id": row["character_id"],
            "dictionary_id": row["dictionary_id"], "project_id": row["project_id"],
            "input": loads_json(row["input_json"], {}), "sent_text": row["sent_text"],
            "duration": row["duration_sec"], "sample_rate": row["sample_rate"], "seed": row["seed"],
            "created_at": row["created_at"],
        }


__all__ = [
    "MAX_TRIAL_TAKES", "TrialContext", "TrialRequest", "TrialService", "copy_into_trials", "line_shape",
    "record_trials", "trial_context", "trial_file_names",
]
