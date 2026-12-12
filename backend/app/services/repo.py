"""Small SQL helpers for projects, lines, characters and takes.

Stage 2 needs only what generation uses. Stages 3-5 add editing on top of these.
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.security import is_safe_name
from app.db.database import dumps_json, loads_json, new_id, utc_now_iso
from app.domain.dictionary import Reading
from app.domain.voice import CharacterVoice, LineInput, RefClip, RefSet
from app.services.dictionary_service import ProjectReading

_FOLDER_FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def generation_job_running(conn: sqlite3.Connection, job_id: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM generation_jobs WHERE id = ? AND status = 'running'", (job_id,)
    ).fetchone() is not None


def folder_name_for(conn: sqlite3.Connection, name: str) -> str:
    """Folder name from the project name, made safe and unique (decision 3-2l)."""
    base = _FOLDER_FORBIDDEN.sub("_", name).strip().rstrip(". ")[:60] or "project"
    if not is_safe_name(base):
        base = f"_{base}"
    candidate, n = base, 2
    while conn.execute("SELECT 1 FROM projects WHERE folder_name = ?", (candidate,)).fetchone():
        candidate, n = f"{base}_{n}", n + 1
    return candidate


def create_project(conn: sqlite3.Connection, name: str) -> dict[str, Any]:
    now = utc_now_iso()
    count = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
    row = {
        "id": new_id(),
        "name": name,
        "folder_name": folder_name_for(conn, name),
        "project_code": f"p{count + 1:03d}",
        "created_at": now,
        "updated_at": now,
    }
    while conn.execute("SELECT 1 FROM projects WHERE project_code = ?", (row["project_code"],)).fetchone():
        count += 1
        row["project_code"] = f"p{count + 1:03d}"
    conn.execute(
        "INSERT INTO projects (id, name, folder_name, project_code, created_at, updated_at) "
        "VALUES (:id, :name, :folder_name, :project_code, :created_at, :updated_at)",
        row,
    )
    return row


def match_key(id_text: str, prefix: str = "") -> str:
    """Decision 4-5, 4-8: numbers compare as numbers ("007" = "7"), other IDs as written."""
    text = id_text.strip()
    if re.fullmatch(r"\d+", text):
        text = str(int(text))
    return f"{prefix}{text}"


def create_line(conn: sqlite3.Connection, project_id: str, **values: Any) -> dict[str, Any]:
    now = utc_now_iso()
    id_text = str(values.pop("source_id_text"))
    row: dict[str, Any] = {
        "id": new_id(),
        "project_id": project_id,
        "source_id_text": id_text,
        "match_key": match_key(id_text),
        "order_value": float(values.pop("order_value")),
        "created_at": now,
        "updated_at": now,
        **values,
    }
    for key in ("cfg_override_json", "passthrough_json", "dict_excludes_json"):
        if key in row and not isinstance(row[key], str):
            row[key] = dumps_json(row[key])
    columns = ", ".join(row)
    conn.execute(f"INSERT INTO lines ({columns}) VALUES ({', '.join(':' + k for k in row)})", row)
    return row


def create_character(conn: sqlite3.Connection, slug: str, display_name: str, **values: Any) -> dict[str, Any]:
    now = utc_now_iso()
    row: dict[str, Any] = {
        "id": new_id(), "slug": slug, "display_name": display_name,
        "created_at": now, "updated_at": now, **values,
    }
    if "cfg_json" in row and not isinstance(row["cfg_json"], str):
        row["cfg_json"] = dumps_json(row["cfg_json"])
    conn.execute(
        f"INSERT INTO characters ({', '.join(row)}) VALUES ({', '.join(':' + k for k in row)})", row
    )
    return row


def add_ref_set(conn: sqlite3.Connection, character_id: str, name: str, *, is_default: bool) -> str:
    set_id = new_id()
    order = conn.execute(
        "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM ref_sets WHERE character_id = ?", (character_id,)
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO ref_sets (id, character_id, name, is_default, sort_order) VALUES (?, ?, ?, ?, ?)",
        (set_id, character_id, name, int(is_default), order),
    )
    return set_id


def add_ref_clip(conn: sqlite3.Connection, ref_set_id: str, rel_path: str, sha256: str, original_name: str = "") -> str:
    clip_id = new_id()
    order = conn.execute(
        "SELECT COALESCE(MAX(sort_order), 0) + 1 FROM ref_clips WHERE ref_set_id = ?", (ref_set_id,)
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO ref_clips (id, ref_set_id, file_rel_path, original_name, sha256, sort_order) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (clip_id, ref_set_id, rel_path, original_name, sha256, order),
    )
    return clip_id


# --- reading for generation ------------------------------------------------------------------


@dataclass(frozen=True)
class LineContext:
    line: dict[str, Any]
    spoken: Reading
    project: dict[str, Any]
    character: CharacterVoice | None
    order_position: int
    has_takes: bool
    next_take_no: int


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def find_character(conn: sqlite3.Connection, speaker: str, data_dir: Path) -> CharacterVoice | None:
    """D-4: the speaker matches a character's display name exactly (spaces around are ignored)."""
    name = speaker.strip()
    if not name:
        return None
    row = conn.execute(
        "SELECT * FROM characters WHERE TRIM(display_name) = ? AND deleted_at IS NULL", (name,)
    ).fetchone()
    if row is None:
        return None
    sets = []
    for ref_set in conn.execute(
        "SELECT * FROM ref_sets WHERE character_id = ? ORDER BY sort_order", (row["id"],)
    ):
        clips = tuple(
            RefClip(path=data_dir / clip["file_rel_path"], sha256=clip["sha256"])
            for clip in conn.execute(
                "SELECT * FROM ref_clips WHERE ref_set_id = ? ORDER BY sort_order", (ref_set["id"],)
            )
        )
        sets.append(RefSet(name=ref_set["name"], is_default=bool(ref_set["is_default"]), clips=clips))
    return CharacterVoice(
        slug=row["slug"],
        display_name=row["display_name"],
        voice_mode=row["voice_mode"],
        voice_caption=row["voice_caption"],
        default_style_caption=row["default_style_caption"],
        default_speed=row["default_speed"],
        cfg=loads_json(row["cfg_json"], {}),
        ref_sets=tuple(sets),
        si_path=data_dir / row["si_rel_path"] if row["si_rel_path"] else None,
        si_sha256=row["si_sha256"],
        lora_path=data_dir / row["lora_rel_path"] if row["lora_rel_path"] else None,
        lora_sha256=row["lora_sha256"],
    )


def character_fixed_seed(conn: sqlite3.Connection, speaker: str) -> int | None:
    row = conn.execute(
        "SELECT seed_mode, fixed_seed FROM characters WHERE TRIM(display_name) = ? AND deleted_at IS NULL",
        (speaker.strip(),),
    ).fetchone()
    if row is None or row["seed_mode"] != "fixed":
        return None
    return row["fixed_seed"]


def line_context(conn: sqlite3.Connection, line_id: str, data_dir: Path) -> LineContext | None:
    line = _row(conn.execute("SELECT * FROM lines WHERE id = ?", (line_id,)).fetchone())
    if line is None:
        return None
    project = _row(conn.execute("SELECT * FROM projects WHERE id = ?", (line["project_id"],)).fetchone())
    position = conn.execute(
        "SELECT COUNT(*) FROM lines WHERE project_id = ? AND deleted_at IS NULL AND order_value <= ?",
        (line["project_id"], line["order_value"]),
    ).fetchone()[0]
    takes = conn.execute(
        "SELECT COUNT(*), COALESCE(MAX(take_no), 0) FROM takes WHERE line_id = ?", (line_id,)
    ).fetchone()
    return LineContext(
        line=line,
        spoken=ProjectReading(conn, line["project_id"]).apply(line),
        project=project or {},
        character=find_character(conn, line["speaker"], data_dir),
        order_position=int(position),
        has_takes=takes[0] > 0,
        next_take_no=int(takes[1]) + 1,
    )


def line_input(line: dict[str, Any]) -> LineInput:
    return LineInput(
        speaker=line["speaker"],
        voice_caption=line["voice_caption"],
        ref_set_name=line["ref_set_name"],
        style_caption=line["style_caption"],
        speed=line["speed"],
        cfg_override=loads_json(line["cfg_override_json"], {}),
    )


def passthrough_value(line: dict[str, Any], *names: str) -> str:
    """A pass-through column's value by name (for {scene_id} and {cut_id})."""
    wanted = {n.lower() for n in names}
    for pair in loads_json(line.get("passthrough_json"), []):
        if isinstance(pair, list) and len(pair) == 2 and str(pair[0]).strip().lower() in wanted:
            return str(pair[1]).strip()
    return ""
