"""Bounded, read-only views of one reviewed variant request."""

from __future__ import annotations

import sqlite3
from collections import Counter
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.config import AppPaths
from app.core.errors import AppError
from app.db.database import loads_json
from app.services import variants

Key = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")]


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    project_id: Key
    request_id: Key
    view: Literal["progress", "takes"]
    take_ids: list[Key] | None = Field(default=None, min_length=1, max_length=50)

    @model_validator(mode="after")
    def selection(self):
        if "take_ids" in self.model_fields_set and (
            self.view != "takes"
            or not self.take_ids
            or len(set(self.take_ids)) != len(self.take_ids)
        ):
            raise ValueError("select distinct take IDs in takes view only")
        return self


def _progress(result, jobs):
    ids = [job["id"] for _, job, _ in jobs]
    if (
        not ids
        or len(set(ids)) != len(ids)
        or ids != result["job_ids"]
        or sum(entry["count"] for entry, _, _ in jobs) != result["total"]
    ):
        raise AppError("request_conflict", status=409)
    issues = []
    for entry, job, options in jobs:
        if (
            entry["count"] != job["requested_count"]
            or not 0 <= job["done_count"] <= entry["count"]
            or (job["status"] == "done" and job["done_count"] != entry["count"])
            or options["variant"]["project_id"] != job["project_id"]
            or options["model_kind"] != result["model_kind"]
        ):
            raise AppError("request_conflict", status=409)
        if job["status"] in ("failed", "canceled"):
            issues.append(
                {
                    **entry,
                    "status": job["status"],
                    "error": job["error_code"],
                    "replaced_by": options.get("replaced_by"),
                }
            )
    saved = sum(job["done_count"] for _, job, _ in jobs)
    states = Counter(job["status"] for _, job, _ in jobs)
    active = next((s for s in ("running", "paused", "queued") if states[s]), None)
    status = active or (
        "failed" if states["failed"] else "canceled" if states["canceled"] else "done"
    )
    return {
        "request_id": result["request_id"],
        "status": status,
        "finished": not active,
        "total": result["total"],
        "saved": saved,
        "remaining": result["total"] - saved,
        "jobs": dict(states),
        **({"issues": issues} if issues else {}),
    }


def _audio(paths: AppPaths, row, take: dict) -> dict:
    if row["file_deleted_at"] or row["rejected"]:
        return {"unavailable": "deleted" if row["file_deleted_at"] else "rejected"}
    if take.get("mismatch") or row["location"] != "local":
        return {"unavailable": "mismatch"}
    if row["deleted_at"] or row["project_deleted"]:
        return {"unavailable": "inactive"}
    try:
        folder = paths.projects_dir / row["folder_name"] / "takes"
        path = paths.data_dir / row["file_rel_path"]
        if (
            folder.parent.parent != paths.projects_dir
            or path.parent != folder
            or path.suffix.lower() not in (".wav", ".mp3")
            or not path.is_absolute()
            or path.resolve() != path
        ):
            return {"unavailable": "outside"}
        if not path.is_file():
            return {"unavailable": "missing"}
        with path.open("rb") as stream:
            if not stream.read(1):
                return {"unavailable": "empty"}
    except (OSError, RuntimeError, ValueError):
        return {"unavailable": "unreadable"}
    return {"path": str(path)}


def _selected(conn, paths, result, selection):
    ids = {t["take_id"] for v in result["variants"] for t in v["takes"]}
    wanted = set(selection) if selection else ids
    if not wanted <= ids:
        raise AppError("not_found", status=404)
    if not wanted:
        return []
    fields = ",".join("?" for _ in wanted)
    rows = {
        row["id"]: row
        for row in conn.execute(
            "SELECT t.id,t.file_rel_path,t.duration_sec,t.location,t.rejected,t.file_deleted_at,"
            "json_extract(t.conditions_json,'$.variant.id') AS variant_id,"
            "l.adopted_take_id,l.deleted_at,p.folder_name,p.deleted_at AS project_deleted "
            "FROM takes t JOIN lines l ON l.id=t.line_id JOIN projects p ON p.id=l.project_id "
            f"WHERE t.id IN ({fields}) AND p.id=?",
            (*wanted, result["project_id"]),
        )
    }
    if rows.keys() != wanted:
        raise AppError("request_conflict", status=409)
    groups = []
    for entry in result["variants"]:
        items = []
        for take in entry["takes"]:
            row = rows.get(take["take_id"])
            if row is None:
                continue
            if row["variant_id"] != entry["variant_id"]:
                raise AppError("request_conflict", status=409)
            items.append(
                {
                    **take,
                    "seed": str(take["seed"]),
                    "duration": row["duration_sec"],
                    "adopted": row["adopted_take_id"] == row["id"],
                    **_audio(paths, row, take),
                }
            )
        if items:
            group = {
                key: entry[key]
                for key in (
                    "line_id",
                    "variant_id",
                    "job_id",
                    "speed",
                    "style_caption",
                    "runtime",
                    "resume",
                )
                if key in entry
            }
            groups.append({**group, "takes": items})
    return groups


def read(conn: sqlite3.Connection, paths: AppPaths, query: Query) -> dict:
    row = conn.execute(
        "SELECT result_json FROM generation_requests WHERE id=? AND project_id=?",
        (query.request_id, query.project_id),
    ).fetchone()
    if row is None:
        raise AppError("not_found", status=404)
    result = loads_json(row[0], {})
    if not isinstance(result, dict) or result.get("variants_version") != 1:
        raise AppError("request_conflict", status=409)
    if result.get("request_id") != query.request_id:
        raise AppError("request_conflict", status=409)
    # DB 9 keeps project_id in the request row, outside result_json.
    result["project_id"] = query.project_id
    try:
        jobs = list(variants.request_jobs(conn, query.project_id, result))
        response = _progress(result, jobs)
        if query.view == "takes":
            variants.results(conn, query.project_id, result, jobs=jobs)
            groups = _selected(conn, paths, result, query.take_ids)
            if groups and all(g["runtime"] == groups[0]["runtime"] for g in groups):
                response["runtime"] = groups[0]["runtime"]
                for group in groups:
                    del group["runtime"]
            response.update(
                project_id=query.project_id, model_kind=result["model_kind"], variants=groups
            )
        return response
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise AppError("request_conflict", status=409) from exc
