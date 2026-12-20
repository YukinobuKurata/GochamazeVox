"""Compute a generation quote in the same SQLite snapshot used for submission."""
from __future__ import annotations

import hashlib
import sqlite3
from typing import Any

from app.core.errors import AppError
from app.db.database import dumps_json, loads_json
from app.domain.batching import MAX_TAKES_PER_REQUEST
from app.domain.fingerprint import fingerprint_parts
from app.domain.retry import NON_RETRYABLE_ERRORS
from app.domain.voice import resolve_voice
from app.services import repo
from app.services.dictionary_service import ProjectReading
from app.services.line_service import model_fingerprint

HARD_LIMIT = 200  # with the over-50 confirmation (decision 7-5)


def validate_count(count: int, confirmed: bool) -> None:
    if count < 1 or count > HARD_LIMIT:
        raise AppError("validation_error", status=422, params={"fields": ["count"]})
    if count > MAX_TAKES_PER_REQUEST and not confirmed:
        raise AppError("too_many_takes", status=409, params={"limit": MAX_TAKES_PER_REQUEST})


def targets(conn: sqlite3.Connection, project_id: str, line_ids: list[str]) -> tuple[str, list[sqlite3.Row]]:
    """Resolve the complete requested set in script order under the caller's writer lock."""
    project = conn.execute(
        "SELECT name FROM projects WHERE id = ? AND deleted_at IS NULL", (project_id,)
    ).fetchone()
    if project is None:
        raise AppError("not_found", status=404, params={"what": "project"})
    marks = ",".join("?" * len(line_ids)) or "''"
    rows = conn.execute(
        f"SELECT * FROM lines WHERE project_id = ? AND deleted_at IS NULL AND id IN ({marks}) "
        "ORDER BY order_value, created_at, rowid",
        (project_id, *line_ids),
    ).fetchall()
    found = {row["id"] for row in rows}
    missing = [line_id for line_id in line_ids if line_id not in found]
    if missing:
        raise AppError("not_found", status=404, params={"what": "line", "ids": missing})
    return project["name"], rows


def amounts_for_submission(quote: dict[str, Any], token: str | None) -> dict[str, int]:
    if token and token != quote["preview_token"]:
        raise AppError("preview_changed", status=409)
    if any(item["error"] and item["add"] for item in quote["lines"]):
        raise AppError("generation_blocked", status=409)
    return {item["line_id"]: item["add"] for item in quote["lines"]}


def digest(value: Any) -> str:
    return hashlib.sha256(dumps_json(value).encode()).hexdigest()


def condition_digest(parts, line, fixed_seed, settings, options):
    active_model = f"model_{settings['model_kind']}_path"
    values = [parts, line["text"], bool(line["generate"]), line["seed"], fixed_seed,
              line["speaker"], line["ref_set_name"], settings.get(active_model)]
    if options.get("model_kind") == "pdd4":
        values.extend([settings["pdd4_dir"], settings["pdd4_python"]])
    return digest(values)


def assets_available(plan) -> bool:
    return all(path.is_file() for path in (*plan.ref_paths, plan.si_path, plan.lora_path) if path is not None)


def job_conditions_match(conn, job, settings, data_dir) -> bool:
    options = loads_json(job["options_json"], {})
    if "variant" in options:
        return False  # Remaining candidates need a new scoped production review.
    if "model_kind" in options:
        settings = {**settings, "model_kind": options["model_kind"]}
    expected = options.get("conditions_digest")
    if not expected:
        # Older unpinned jobs predate PDD. Never retry them with distilled weights.
        return settings["model_kind"] != "pdd4"
    ctx = repo.line_context(conn, job["line_id"], data_dir)
    if ctx is None or ctx.line["deleted_at"]:
        return False
    line = ctx.line
    fixed_seed = repo.character_fixed_seed(conn, line["speaker"])
    plan = resolve_voice(
        repo.line_input(line), ctx.character, model_kind=settings["model_kind"], use_lora=not options.get("no_lora")
    )
    if plan.error or not ctx.spoken.text or not assets_available(plan):
        return False
    parts = fingerprint_parts(ctx.spoken.text, plan, model=model_fingerprint(settings), source_text=ctx.spoken.source)
    return expected == condition_digest(parts, line, fixed_seed, settings, options)


def describe(conn, project_id, rows, settings, options, data_dir, count, mode, respect, *, project_name=None):
    take_counts = {
        r[0]: (int(r[1]), int(r[2] or 0))
        for r in conn.execute(
            "SELECT t.line_id, COUNT(*), SUM(t.rejected) FROM takes t JOIN lines l ON l.id=t.line_id "
            "WHERE l.project_id=? AND t.file_deleted_at IS NULL GROUP BY t.line_id", (project_id,))
    }
    pending = dict(conn.execute(
        "SELECT line_id, SUM(MAX(0, requested_count-done_count)) FROM generation_jobs "
        "WHERE project_id=? AND kind='line' AND status IN ('running','paused','queued') GROUP BY line_id",
        (project_id,)))
    reading = ProjectReading(conn, project_id)
    speakers, available = {}, {}
    items = []
    conditions = {}
    for row in rows:
        line = dict(row)
        lid, speaker = line["id"], line["speaker"]
        if speaker not in speakers:
            speakers[speaker] = (repo.find_character(conn, speaker, data_dir), repo.character_fixed_seed(conn, speaker))
        voice, fixed_seed = speakers[speaker]
        plan = resolve_voice(repo.line_input(line), voice, model_kind=settings["model_kind"],
                             use_lora=not options["no_lora"])
        spoken = reading.apply(line)
        error = plan.error or (None if spoken.text else "empty_text")
        for path in [*plan.ref_paths, plan.si_path, plan.lora_path]:
            if path is not None:
                if path not in available:
                    available[path] = path.is_file()
                if not available[path] and error is None:
                    error = "ref_not_found" if path in plan.ref_paths else (
                        "speaker_inversion_missing" if path == plan.si_path else "lora_not_found")
        done, rejected = take_counts.get(lid, (0, 0))
        waiting = pending.get(lid, 0)
        needed = count if mode == "add" else max(0, count - done - waiting)
        reason = "disabled" if respect and not row["generate"] else "satisfied" if not needed else None
        parts = fingerprint_parts(spoken.text, plan, model=model_fingerprint(settings), source_text=spoken.source)
        conditions[lid] = condition_digest(parts, line, fixed_seed, settings, options)
        items.append({"line_id": lid, "existing": done, "rejected": rejected, "adoptable": done - rejected,
                      "pending": waiting, "add": 0 if reason else needed,
                      "speaker": speaker, "voice_mode": plan.mode, "reference_clips": len(plan.ref_paths),
                      "skip": reason, "warnings": plan.warnings, "error": error})
    result = {"project_id": project_id, "location": options["location"], "mode": mode, "lines": items,
              "model_kind": settings["model_kind"], "total": sum(item["add"] for item in items)}
    if project_name is not None:
        result["project"] = project_name
        for item, row in zip(items, rows, strict=True):
            item["source_id"] = row["source_id_text"]
    result["preview_token"] = digest([result, conditions, options, count])
    return result, conditions


def verify_job(conn, job_id, project_id, *, retry, settings=None, data_dir=None):
    job = conn.execute(
        "SELECT id, project_id, line_id, status, requested_count, done_count, error_code, options_json "
        "FROM generation_jobs WHERE id=? AND project_id=? AND kind='line'",
        (job_id, project_id)).fetchone()
    if job is None:
        raise AppError("not_found", status=404)
    if retry and job["status"] != "failed":
        raise AppError("job_not_failed", status=409)
    options = loads_json(job["options_json"], {})
    if options.get("location", "local") != "local":
        raise AppError("local_jobs_only", status=409)
    if retry:
        if "variant" in options:
            raise AppError("preview_changed", status=409)
        if options.get("model_kind") == "pdd4":
            raise AppError("pdd4_local_only", status=409)
        if job["error_code"] in NON_RETRYABLE_ERRORS:
            raise AppError("preview_changed", status=409)
        if settings is not None and data_dir is not None and not job_conditions_match(conn, job, settings, data_dir):
            raise AppError("preview_changed", status=409)
