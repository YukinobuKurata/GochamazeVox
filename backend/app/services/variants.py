"""Reviewed, local variants. One immutable request, one queue job per variant."""

from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import replace
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.errors import AppError
from app.core.security import is_within
from app.db.database import dumps_json, loads_json, new_id, utc_now_iso
from app.domain.audio_io import probe_ffmpeg
from app.domain.fingerprint import variant_source
from app.domain.seeds import candidate_seed, random_base_seed
from app.engine.engine import runtime_paths
from app.services import generation_preview, repo
from app.services.env_service import runtime_items
from app.services.generation_audio import GenerationAudio
from app.services.generation_prepare import Prepared, prepare
from app.services.review import Review


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Variant(Strict):
    variant_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,40}$")
    speed: float = Field(ge=0.25, le=4, allow_inf_nan=False)
    style_caption: str = Field(min_length=1, max_length=4000)
    count: int = Field(ge=1, le=20)
    base_seed: int | None = Field(default=None, ge=0, lt=2**62)
    resume_job_id: str | None = Field(default=None, min_length=1, max_length=80)

    @field_validator("style_caption")
    @classmethod
    def clean_style(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("empty style")
        return value.strip()


class VariantLine(Strict):
    line_id: str = Field(min_length=1, max_length=80)
    variants: list[Variant] = Field(min_length=1, max_length=20)


class Batch(Strict):
    project_id: str = Field(min_length=1, max_length=80)
    request_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    model_kind: Literal["normal", "pdd4"]
    lines: list[VariantLine] = Field(min_length=1, max_length=20)
    preview_token: str | None = Field(default=None, min_length=1, max_length=100)


def _check_assets(plan, root: Path) -> None:
    assets = list(zip(plan.ref_paths, plan.ref_sha256, strict=True))
    if plan.si_path:
        assets.append((plan.si_path, plan.si_sha256))
    for path, expected in assets:
        try:
            if is_within(path.resolve(), root) and path.is_file():
                with path.open("rb") as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() == expected:
                        continue
        except OSError:
            pass
        raise AppError("preview_changed", status=409)


def resolve(
    ctx: repo.LineContext, settings: dict, variant: dict, root: Path
) -> tuple[Prepared, dict, str]:
    """Use the same resolver at review, admission and every local chunk."""
    line = ctx.line
    if not line["generate"] or line["deleted_at"] or ctx.project.get("deleted_at"):
        raise AppError("generation_blocked", status=409)
    # Never use a line's first-generation seed implicitly for multiple variants.
    options = {"no_lora": True, "resolved_base_seed": variant.get("base_seed") or 0}
    original = prepare(ctx, settings, options, None)
    _check_assets(original.plan, root)
    effective = replace(
        ctx, line={**line, "speed": variant["speed"], "style_caption": variant["style_caption"]}
    )
    prepared = prepare(effective, settings, options, None)
    source = {
        k: line[k]
        for k in (
            "text",
            "reading",
            "speaker",
            "ref_set_name",
            "style_caption",
            "speed",
            "voice_caption",
            "seed",
            "cfg_override_json",
            "dict_enabled",
            "dict_on_reading",
            "dict_excludes_json",
        )
    }
    kind = settings["model_kind"]
    signature = generation_preview.digest(
        [
            "variants-v1",
            line["project_id"],
            line["id"],
            source,
            original.parts,
            prepared.parts,
            prepared.plan.speed,
            prepared.plan.character_slug,
            prepared.plan.ref_set_name,
            runtime_paths(settings),
            settings.get(f"model_{kind}_path"),
            GenerationAudio.from_settings(settings).conditions(),
        ]
    )
    metadata = {
        "version": 1,
        "id": variant["variant_id"],
        "original": {key: original.parts[key] for key in ("speed", "style")},
        "source": variant_source(line),
    }
    return prepared, metadata, signature


def prepare_job(ctx, settings, options, root):
    v = options["variant"]
    if v["version"] != 1 or ctx.line["project_id"] != v["project_id"]:
        raise AppError("preview_changed", status=409)
    prepared, _, signature = resolve(ctx, settings, v, root)
    if signature != options["conditions_digest"]:
        raise AppError("preview_changed", status=409)
    return prepared


def _resume(conn, batch, lid, item, signature):
    previous = conn.execute(
        "SELECT * FROM generation_jobs WHERE project_id=? AND line_id=? AND id=?",
        (batch.project_id, lid, item.resume_job_id),
    ).fetchone()
    if previous and previous["status"] in ("failed", "canceled"):
        options = loads_json(previous["options_json"], {})
        old = options.get("variant", {})
        if (
            old.get("variant_id") == item.variant_id
            and old["speed"] == item.speed
            and old["style_caption"] == item.style_caption
            and options.get("conditions_digest") == signature
            and not options.get("replaced_by")
            and item.base_seed is None
            and previous["requested_count"] - previous["done_count"] == item.count
        ):
            return {
                "request_id": options["request_id"],
                "job_id": item.resume_job_id,
                "first_index": old.get("first_index", 0) + previous["done_count"],
                "base_seed": candidate_seed(old["base_seed"], previous["done_count"]),
            }
    raise AppError("request_conflict", status=409)


def _quote(conn, batch, settings, root):
    by_id = {row.line_id: row.variants for row in batch.lines}
    count = sum(len(items) for items in by_id.values())
    total = sum(item.count for items in by_id.values() for item in items)
    if (
        len(by_id) != len(batch.lines)
        or count > 20
        or total > 50
        or any(len({v.variant_id for v in items}) != len(items) for items in by_id.values())
    ):
        raise AppError("validation_error", status=422, params={"fields": ["lines"]})
    name, rows = generation_preview.targets(conn, batch.project_id, list(by_id))
    missing = [
        i["key"]
        for i in runtime_items(settings)
        if not i["ok"] and i["key"] not in ("model_int8", "tokenizer_int8")
    ]
    if missing:
        raise AppError("engine_not_configured", status=409, params={"what": missing})
    audio = GenerationAudio.from_settings(settings)
    if audio.fmt == "mp3":
        if not probe_ffmpeg(audio.ffmpeg_path)["available"]:
            raise AppError("ffmpeg_not_found", status=409)
    lines, jobs = [], []
    for row in rows:
        lid = row["id"]
        ctx = repo.line_context(conn, lid, root)
        pending = conn.execute(
            "SELECT COALESCE(SUM(requested_count-done_count),0) FROM generation_jobs "
            "WHERE line_id=? AND status IN ('queued','running','paused')",
            (lid,),
        ).fetchone()[0]
        existing = conn.execute(
            "SELECT COUNT(*) FROM takes WHERE line_id=? AND file_deleted_at IS NULL", (lid,)
        ).fetchone()[0]
        variants = []
        for item in by_id[lid]:
            v = item.model_dump(exclude_none=True)
            try:
                prepared, metadata, signature = resolve(ctx, settings, v, root)
                if item.resume_job_id:
                    v["resume"] = _resume(conn, batch, lid, item, signature)
            except AppError as exc:
                exc.params.update(line_id=lid, variant_id=item.variant_id)
                raise
            variants.append(v)
            jobs.append((lid, v, metadata, signature))
        lines.append(
            {
                "line_id": lid,
                "source_id": row["source_id_text"],
                "speaker": row["speaker"],
                "text": row["text"],
                "reading": row["reading"],
                "spoken": ctx.spoken.text,
                "existing": existing,
                "pending": pending,
                "warnings": prepared.plan.warnings,
                "voice_mode": prepared.plan.mode,
                "ref_set": prepared.plan.ref_set_name,
                "variants": variants,
            }
        )
    return {
        "project_id": batch.project_id,
        "project": name,
        "request_id": batch.request_id,
        "location": "local",
        "model_kind": batch.model_kind,
        "total": total,
        "variant_count": count,
        "lines": lines,
        **audio.conditions(),
    }, jobs


def submit(
    conn: sqlite3.Connection, batch: Batch, settings: dict, root: Path, instance: str
) -> dict:
    """Called under BEGIN IMMEDIATE so admission, replacements and request ID are atomic."""
    signature = generation_preview.digest(
        ["variants-v1", batch.model_dump(exclude={"preview_token"})]
    )
    previous = conn.execute(
        "SELECT * FROM generation_requests WHERE id=?", (batch.request_id,)
    ).fetchone()
    if previous:
        if previous["signature"] != signature or not batch.preview_token:
            raise AppError("request_conflict", status=409)
        return loads_json(previous["result_json"], {})
    quote, jobs = _quote(conn, batch, {**settings, "model_kind": batch.model_kind}, root)
    preview = Review(batch.preview_token).preview(quote, [instance, signature, jobs])
    if preview:
        return {**quote, "preview_token": preview["preview_token"]}
    order = conn.execute("SELECT COALESCE(MAX(queue_order), 0) FROM generation_jobs").fetchone()[0]
    now = utc_now_iso()
    entries = []
    for lid, v, metadata, condition in jobs:
        job_id = new_id()
        order += 1
        resume = v.get("resume")
        if resume:
            conn.execute(
                "UPDATE generation_jobs SET options_json=json_set(options_json,'$.replaced_by',?) WHERE id=?",
                (job_id, resume["job_id"]),
            )
        seed = resume["base_seed"] if resume else v.get("base_seed")
        if seed is None:
            seed = random_base_seed()
        variant = {
            **v,
            "version": 1,
            "project_id": batch.project_id,
            "base_seed": seed,
            "first_index": resume["first_index"] if resume else 0,
        }
        options = {
            "location": "local",
            "no_lora": True,
            "request_id": batch.request_id,
            "model_kind": batch.model_kind,
            "conditions_digest": condition,
            "variant": variant,
            "variant_metadata": metadata,
        }
        conn.execute(
            "INSERT INTO generation_jobs (id,project_id,kind,line_id,requested_count,options_json,status,queue_order,created_at)"
            " VALUES(?,?,'line',?,?,?,'queued',?,?)",
            (job_id, batch.project_id, lid, v["count"], dumps_json(options), order, now),
        )
        entries.append(
            {"line_id": lid, "variant_id": v["variant_id"], "job_id": job_id, "count": v["count"]}
        )
    result = {
        "variants_version": 1,
        "request_id": batch.request_id,
        "model_kind": batch.model_kind,
        "total": quote["total"],
        "job_ids": [e["job_id"] for e in entries],
        "variants": entries,
    }
    conn.execute(
        "INSERT INTO generation_requests VALUES(?,?,?,?,?)",
        (batch.request_id, batch.project_id, signature, dumps_json(result), now),
    )
    return result


def request_jobs(conn, pid, result):
    """Resolve just the reviewed jobs, also for progress polls without any takes."""
    for entry in result["variants"]:
        job = conn.execute(
            "SELECT * FROM generation_jobs WHERE id=? AND project_id=? AND line_id=?",
            (entry["job_id"], pid, entry["line_id"]),
        ).fetchone()
        if not job:
            raise AppError("request_conflict", status=409)
        options = loads_json(job["options_json"], {})
        v = options["variant"]
        if options["request_id"] != result["request_id"] or v["variant_id"] != entry["variant_id"]:
            raise AppError("request_conflict", status=409)
        yield entry, job, options


def results(conn, pid, result, *, jobs=None):
    """Join by stable IDs, never by timestamps, paths, or the order of the take list."""
    if jobs is None:
        jobs = request_jobs(conn, pid, result)
    for entry, job, options in jobs:
        v = options["variant"]
        first = v["first_index"]
        takes = []
        for row in conn.execute(
            "SELECT id,candidate_index,seed,conditions_json,file_deleted_at,rejected FROM takes "
            "WHERE job_id=? AND line_id=? ORDER BY candidate_index",
            (job["id"], entry["line_id"]),
        ):
            idx = row["candidate_index"]
            if idx != len(takes) or idx >= entry["count"]:
                raise AppError("request_conflict", status=409)
            conditions = loads_json(row["conditions_json"], {})
            actual = {
                "speed": conditions.get("speed"),
                "style_caption": conditions["request"].get("style_caption"),
                "model_kind": conditions["model"].get("kind"),
            }
            expected = {
                "speed": v["speed"],
                "style_caption": v["style_caption"],
                "model_kind": result["model_kind"],
            }
            runtime = {"model_kind": actual["model_kind"], "steps": conditions["model"].get("num_steps"),
                       "irodori_commit": conditions.get("irodori_commit")}
            entry.setdefault("runtime", runtime)
            take = {
                "index": first + idx,
                "take_id": row["id"],
                "seed": row["seed"],
                "head_trim_sec": conditions.get("head_trim_sec"),
            }
            if runtime != entry["runtime"] or runtime["steps"] != (4 if result["model_kind"] == "pdd4" else 40):
                take.update(mismatch=True, runtime=runtime)
            if actual != expected or row["seed"] != candidate_seed(v["base_seed"], idx):
                take.update(mismatch=True, actual=actual)
            if row["file_deleted_at"] or row["rejected"]:
                take["unavailable"] = True
            takes.append(take)
        if job["done_count"] != len(takes):
            raise AppError("request_conflict", status=409)
        entry.update(
            status=job["status"],
            saved=len(takes),
            remaining=entry["count"] - len(takes),
            error=job["error_code"],
            speed=v["speed"],
            style_caption=v["style_caption"],
            base_seed=v["base_seed"],
            first_index=first,
            takes=takes,
        )
        if v.get("resume"):
            entry["resume"] = v["resume"]
        if options.get("replaced_by"):
            entry["replaced_by"] = options["replaced_by"]
    return result
