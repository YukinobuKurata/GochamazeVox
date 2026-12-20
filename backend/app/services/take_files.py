"""Take file names and take records, shared by the generation queue and the result import (D-43)."""
from __future__ import annotations

import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.config import AppPaths
from app.core.security import MAX_PATH_LENGTH
from app.db.database import Database, dumps_json, new_id, utc_now_iso
from app.domain.audio_io import audio_ext
from app.domain.filenames import NameContext, fit_to_folder, with_suffix
from app.domain.seeds import candidate_seed
from app.services import repo
from app.services.generation_audio import GenerationAudio, line_detail
from app.services.generation_prepare import Prepared

log = logging.getLogger(__name__)


def takes_dir(paths: AppPaths, project: dict[str, Any]) -> Path:
    folder = paths.projects_dir / project["folder_name"] / "takes"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def take_file_names(
    db: Database, paths: AppPaths, ctx: repo.LineContext, plan: Any, settings: dict[str, Any], folder: Path, size: int
) -> list[tuple[int, str]]:
    """``size`` new (take number, file name) pairs for the line. Never an existing name (3-2k)."""
    with db.readonly() as conn:
        next_no = int(conn.execute("SELECT COALESCE(MAX(take_no), 0) + 1 FROM takes WHERE line_id = ?", (ctx.line["id"],)).fetchone()[0])
        used = {r[0] for r in conn.execute("SELECT file_rel_path FROM takes")}
    rel_folder = folder.relative_to(paths.data_dir).as_posix()
    ext = audio_ext(settings.get("take_audio_format", "wav"))
    now = datetime.now()
    line = ctx.line
    names: list[tuple[int, str]] = []
    for take_no in range(next_no, next_no + size):
        name_ctx = NameContext(
            created=now,
            project_code=ctx.project["project_code"],
            project_name=ctx.project["name"],
            order_position=ctx.order_position,
            line_id=line["source_id_text"],
            character=plan.character_slug,
            take_no=take_no,
            scene_id=repo.passthrough_value(line, "シーン", "scene", "scene_id"),
            cut_id=repo.passthrough_value(line, "カット", "cut", "cut_id"),
            used_speaker_inversion=plan.si_path is not None,
            used_lora=plan.lora_path is not None,
            text=line["text"],
        )
        base_name = fit_to_folder(settings["take_filename_template"], name_ctx, len(str(folder)), MAX_PATH_LENGTH, ext=ext)
        name, n = base_name, 2
        taken = {chosen for _, chosen in names}
        while (folder / name).exists() or f"{rel_folder}/{name}" in used or name in taken:
            name, n = with_suffix(base_name, n), n + 1
        names.append((take_no, name))
    return names


def insert_take(
    conn: sqlite3.Connection,
    *,
    line_id: str,
    take_no: int,
    file_rel_path: str,
    duration_sec: float,
    sample_rate: int,
    seed: int,
    base_seed: int,
    candidate_index: int,
    fingerprint: str,
    fingerprint_parts: dict[str, str],
    conditions: dict[str, Any],
    job_id: str | None,
    created_at: str,
    location: str,
    gpu_name: str | None,
    task_id: str | None,
) -> str:
    take_id = new_id()
    conn.execute(
        "INSERT INTO takes (id, line_id, take_no, file_rel_path, duration_sec, sample_rate, seed, base_seed, "
        "candidate_index, fingerprint, fingerprint_parts_json, conditions_json, job_id, created_at, location, "
        "gpu_name, task_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            take_id, line_id, take_no, file_rel_path, float(duration_sec), int(sample_rate), int(seed), int(base_seed),
            int(candidate_index), fingerprint, dumps_json(fingerprint_parts), dumps_json(conditions), job_id, created_at,
            location, gpu_name, task_id,
        ),
    )
    return take_id


def store_local_takes(
    db: Database, paths: AppPaths, prepared: Prepared[repo.LineContext], task: dict[str, Any],
    names: list[tuple[int, str]], result: dict[str, Any], audio: GenerationAudio,
) -> list[str]:
    """Commit the complete chunk and progress together. Preserve late files without registering them."""
    ctx, plan, fields = prepared.ctx, prepared.plan, prepared.fields
    job_id = task["job_id"]
    runtime = result.get("runtime") or {}
    now = utc_now_iso()
    ids = []
    done = task["first_index"]
    with db.transaction() as conn:
        if not repo.generation_job_running(conn, job_id):
            return []
        for index, ((take_no, _), take) in enumerate(zip(names, result.get("takes", []), strict=True)):
            path = Path(take["path"]).resolve()
            expected = candidate_seed(task["base_seed"], done + index)
            if int(take["seed"]) != expected:
                log.warning("Seed differs from the plan: %s != %s", take["seed"], expected)
            conditions = {
                "model": {"kind": task["model_kind"], **(runtime.get("model") or {})},
                "irodori_commit": (runtime.get("versions") or {}).get("irodori_commit"),
                "request": dict(fields),
                "voice": {
                    "mode": plan.mode, "character": plan.character_slug, "ref_set": plan.ref_set_name,
                    "ref_files": [{"path": str(p), "sha256": s} for p, s in zip(plan.ref_paths, plan.ref_sha256, strict=True)],
                    "speaker_inversion_sha256": plan.si_sha256, "lora_sha256": plan.lora_sha256,
                },
                "speed": plan.speed,
                "warnings": plan.warnings,
                "messages": result.get("messages", []),
                "head_trim_sec": take.get("head_trim_sec"),
                "num_candidates_in_call": len(names),
                "location": runtime.get("location", "local"),
                "gpu": runtime.get("gpu_name"),
                "versions": runtime.get("versions") or {},
                **audio.conditions(),
                "line_detail": line_detail(ctx.line),
            }
            if "variant_metadata" in task:
                conditions["variant"] = task["variant_metadata"]
            if task["model_kind"] == "pdd4":
                conditions["line_detail"].pop("cfg_override", None)
            take_id = insert_take(
                conn, line_id=ctx.line["id"], take_no=take_no,
                file_rel_path=path.relative_to(paths.data_dir.resolve()).as_posix(),
                duration_sec=take["duration_sec"], sample_rate=take["sample_rate"], seed=take["seed"],
                base_seed=task["base_seed"], candidate_index=done + index, fingerprint=task["fingerprint"],
                fingerprint_parts=task["fingerprint_parts"], conditions=conditions, job_id=job_id, created_at=now,
                location=runtime.get("location", "local"), gpu_name=runtime.get("gpu_name"), task_id=task["task_id"],
            )
            ids.append(take_id)
        conn.execute(
            "UPDATE generation_jobs SET done_count = ? WHERE id = ?", (done + len(ids), job_id)
        )
    return ids
