"""Static checks only. No worker, preview handle, test write or model load."""

import hashlib
import os
import shutil
from pathlib import Path

from pydantic import Field, model_validator

from app.core.errors import AppError
from app.core.security import is_safe_name
from app.db.database import utc_now_iso
from app.domain.voice import LineInput, resolve_voice
from app.services import repo
from app.services.character_service import CharacterService, Name
from app.services.env_service import runtime_items
from app.services.production_receipts import csv_state, lookup
from app.services.production_setup import Key, Strict, active, find, incomplete, state_digest
from app.services.setup_files import local, read_wav
from app.sources.csv_source import SourceReadError


class Query(Strict):
    filename: Name | None = None
    project_id: Name | None = None
    line_ids: list[Name] = Field(default_factory=list, max_length=100)
    speakers: list[Name] = Field(default_factory=list, max_length=100)
    setup_request_id: Key | None = None
    import_request_id: Key | None = None

    @model_validator(mode="after")
    def valid(self):
        if bool(self.project_id) != bool(self.line_ids) or (self.filename and self.project_id):
            raise ValueError("specify CSV or project and lines")
        return self


def csv_path(c, filename):
    path = c.paths.data_dir / "production-inbox" / filename
    if not is_safe_name(filename) or not filename.lower().endswith(".csv") or path.is_reserved():
        raise AppError("validation_error", status=422)
    try:
        if local(path).is_file() and path.stat().st_nlink == 1:
            return path
    except (ValueError, OSError):
        pass
    raise AppError("source_changed", status=409)


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def recover(conn, c, query, settings):
    results = {}
    if query.setup_request_id:
        detail = lookup(conn, "production_setup", query.setup_request_id)
        results["setup"] = detail
        if detail:
            try:
                now = state_digest(
                    conn,
                    CharacterService(c.db, c.paths),
                    detail["speaker_ids"],
                    settings,
                    detail["engine"],
                )
                detail["current"] = now == detail["state"]
            except (AppError, ValueError, OSError):
                detail["current"] = False
    if query.import_request_id:
        detail = lookup(conn, "production_csv", query.import_request_id)
        results["import"] = detail
        if detail:
            pid = detail["project_id"]
            detail["current"] = (
                bool(
                    conn.execute(
                        "SELECT 1 FROM projects WHERE id=? AND deleted_at IS NULL", (pid,)
                    ).fetchone()
                )
                and csv_state(conn, pid) == detail["state"]
            )
    return results


def check(c, query):
    settings = c.settings.get_all()
    profile = c.setup_profile
    root = c.paths.data_dir
    worker = c.generation.engine.snapshot()
    checks = {
        i["key"]: i["ok"]
        for i in runtime_items(settings)
        if not i["key"].endswith("_int8") or settings["model_kind"] == "int8"
    }
    engine = {
        "kind": settings["model_kind"],
        "location": settings["generation_location"],
        "format": settings["take_audio_format"],
        "checks": checks,
        "configured": all(checks.values()),
        "python_explicit": bool(settings["itts_v5_python"]),
        "revision_verified": checks.get("itts_v5_commit", False),
        "candidate_id": "normal-local" if profile and profile.engine else None,
        "worker": worker["state"],
        "model_loaded": worker["model_loaded"],
        # This static, read-only check never starts the inference worker.
        "auxiliary_cache": "not_checked",
        "gpu_last_seen": worker["gpu"],
        "free_vram": None,
    }
    issues = []
    verified = {}

    def block(code, target="", action="inspect"):
        issues.append({"code": code, "target": target, "suggested_action": action})

    if (
        not all(checks.values())
        or engine["kind"] != "normal"
        or engine["location"] != "local"
        or engine["format"] != "wav"
    ):
        block("normal_local_wav_required", action="verify_settings")
    if worker["state"] not in ("stopped", "idle"):
        block("worker_busy")
    free = shutil.disk_usage(root).free
    writable = os.access(root, os.W_OK)
    if not free or not writable:
        block("storage_unavailable")
    tasks = []
    script = {}
    with c.db.readonly() as conn:
        if profile:
            for cid in incomplete(conn, c.paths.characters_dir):
                block("incomplete_setup_files", cid, "manual_reconciliation")
            try:
                profile.verify()
            except (OSError, ValueError):
                block("runtime_changed")
            if profile.engine and any(
                settings[k] and Path(settings[k]) != Path(v) for k, v in profile.engine.items()
            ):
                block("engine_conflict")
        recovered = recover(conn, c, query, settings)
        for key, receipt in recovered.items():
            if receipt is None or not receipt["current"]:
                block("receipt_missing_or_changed", key, "reconcile")
        busy = active(conn)
        conn_target = [
            dict(row)
            for row in conn.execute(
                "SELECT id,line_id,status FROM generation_jobs WHERE project_id=? AND status IN ('queued','running','paused')",
                (query.project_id,),
            )
            if row["line_id"] in query.line_ids
        ]
        if busy:
            block("jobs_active", action="list_jobs")
        if query.filename:
            try:
                preview = c.sync.import_preview_new(
                    "csv", str(csv_path(c, query.filename)), diagnose=True
                )
                codes = {item["code"] for item in preview["issues"]}
                ok = bool(preview["new"]) and not codes.intersection(
                    {
                        "id_empty",
                        "id_duplicate",
                        "id_formula",
                        "generate_value_unknown",
                        "number_invalid",
                    }
                )
                script = {
                    "importable": ok,
                    "issues": sorted(codes),
                    "excluded": [r["id"] for r in preview["new"] if not r["generate"]],
                }
                for r in preview["new"]:
                    if r["generate"]:
                        tasks.append((r["speaker"].strip(), r["ref_set_name"], r["id"], None))
                if len(tasks) > 100:
                    block("too_many_lines", action="inspect_csv")
                    tasks = tasks[:100]
                if not ok:
                    block("invalid_csv")
            except (AppError, SourceReadError, OSError):
                script = {"importable": False}
                block("invalid_csv")
        for lid in query.line_ids:
            ctx = repo.line_context(conn, lid, root)
            if (
                not ctx
                or ctx.line["project_id"] != query.project_id
                or ctx.project.get("deleted_at")
                or ctx.line["deleted_at"]
                or not ctx.line["generate"]
                or not ctx.spoken.text.strip()
            ):
                block("invalid_line", lid)
                continue
            tasks.append((ctx.line["speaker"].strip(), ctx.line["ref_set_name"], lid, ctx))
        for name in query.speakers:
            if not any(task[0] == name for task in tasks):
                tasks.append((name, "", "", None))
        speakers = []
        for name, group, lid, ctx in tasks:
            rows = find(conn, name)
            info = {"name": name, "line": lid, "registered": len(rows) == 1}
            speakers.append(info)
            if len(rows) != 1:
                block("ambiguous_speaker" if rows else "missing_speaker", name, "verify_speaker")
                continue
            char = repo.find_character(conn, name, root)
            line = repo.line_input(ctx.line) if ctx else LineInput(name, "", group, "", None, {})
            voice = resolve_voice(line, char, model_kind=settings["model_kind"], use_lora=False)
            info.update(
                id=rows[0]["id"],
                mode=voice.mode,
                group=voice.ref_set_name,
                sha256=voice.ref_sha256,
                warnings=voice.warnings,
            )
            if ctx:
                info["spoken"] = ctx.spoken.text
            if voice.error or voice.mode not in ("reference", "voice_caption"):
                block(voice.error or "unsupported_voice", name)
            for path, sha in zip(voice.ref_paths, voice.ref_sha256, strict=True):
                try:
                    if not path.is_relative_to(c.paths.characters_dir):
                        raise ValueError
                    if path not in verified:
                        verified[path] = read_wav(path)[1]["sha256"]
                    if verified[path] != sha:
                        raise ValueError
                except (OSError, ValueError):
                    block("invalid_reference", name, "verify_speaker")
    return {
        "ready": not issues and bool(query.line_ids),
        "prepared": not issues,
        "engine": engine,
        "script": script,
        "speakers": speakers,
        "jobs": busy,
        "target_jobs": conn_target,
        "receipts": recovered,
        "storage": {"free_bytes": free, "writable_estimate": writable},
        "checked_at": utc_now_iso(),
        "blocking_issues": issues,
    }
