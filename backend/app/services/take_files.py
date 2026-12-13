"""Take file names and take records, shared by the generation queue and the result import (D-43)."""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.config import AppPaths
from app.core.security import MAX_PATH_LENGTH
from app.db.database import Database, dumps_json, new_id
from app.domain.audio_io import audio_ext
from app.domain.filenames import NameContext, fit_to_folder, with_suffix
from app.services import repo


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
