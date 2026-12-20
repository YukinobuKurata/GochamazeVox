"""Generation, environment and events (docs/ARCHITECTURE.md chapter 6)."""
from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import Container, get_container
from app.core.errors import AppError
from app.core.security import is_within
from app.domain.audio_io import audio_media_type
from app.domain.retry import NON_RETRYABLE_ERRORS, can_retry_job
from app.services import generation_preview, variants
from app.services.env_service import check_environment
from app.services.waveform_service import Waveform, take_waveform

router = APIRouter(prefix="/api/v1")


class JobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    line_ids: list[str] = Field(min_length=1, max_length=5000)
    count: int
    request_id: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    preview_token: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")
    mode: Literal["add", "total"] = "add"
    # Labels a CLI selection for recovery. Only the explicit IDs determine the jobs.
    selector: Literal["all", "ungenerated", "unadopted", "stale"] | None = None
    no_lora: bool = False
    base_seed: int | None = Field(default=None, ge=0, le=2**62)
    confirm_over_limit: bool = False
    respect_generate_flag: bool = True
    location: str | None = Field(default=None, max_length=20)  # None: the setting


@router.post("/generation/jobs")
def create_jobs(body: JobRequest, c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.generation.enqueue(**body.model_dump())


@router.post("/generation/preview")
def preview_jobs(body: JobRequest, c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.generation.enqueue(**body.model_dump(), preview=True)


@router.get("/generation/requests/{request_id}")
def request_result(request_id: str, c: Container = Depends(get_container)) -> dict[str, Any]:
    from app.db.database import loads_json
    with c.db.readonly() as conn:
        conn.execute("BEGIN")  # Read job progress and candidates in one SQLite snapshot.
        row = conn.execute("SELECT * FROM generation_requests WHERE id=?", (request_id,)).fetchone()
        if row is None:
            raise AppError("not_found", status=404)
        result = loads_json(row["result_json"], {})
        if result.get("variants_version") == 1:
            variants.results(conn, row["project_id"], result)
        return {"project_id": row["project_id"], **result}


@router.post("/projects/{project_id}/jobs/{job_id}/{operation}")
def control_job(project_id: str, job_id: str, operation: Literal["retry","cancel"],
                c: Container = Depends(get_container)) -> dict[str, Any]:
    action = c.generation.retry if operation == "retry" else c.generation.remove_job
    action(job_id, project_id=project_id)
    return {"job_id": job_id, "operation": operation}


class TaskExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    line_ids: list[str] = Field(min_length=1, max_length=5000)
    count: int = Field(ge=1, le=200)
    base_seed: int | None = Field(default=None, ge=0, le=2**62)
    respect_generate_flag: bool = True


class TaskImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=1000)


@router.post("/generation/tasks/export")
def export_tasks(body: TaskExportRequest, c: Container = Depends(get_container)) -> dict[str, Any]:
    """Write the tasks of the chosen lines to a package (ZIP), to run elsewhere (D-44)."""
    return c.exchange.export(
        body.project_id, body.line_ids, body.count, base_seed=body.base_seed,
        respect_generate_flag=body.respect_generate_flag,
    )


@router.post("/generation/tasks/import")
def import_tasks(body: TaskImportRequest, c: Container = Depends(get_container)) -> dict[str, Any]:
    """Import the takes made from a package (a results folder or ZIP on this PC)."""
    return c.exchange.import_results(body.path)


@router.get("/generation/status")
def generation_status(c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.generation.status()


@router.get("/generation/jobs")
def list_jobs(active: bool = True, c: Container = Depends(get_container)) -> list[dict[str, Any]]:
    return c.generation.jobs(active_only=active)


@router.post("/generation/pause")
def pause(c: Container = Depends(get_container)) -> dict[str, Any]:
    c.generation.pause()
    return c.generation.status()


@router.post("/generation/resume")
def resume(c: Container = Depends(get_container)) -> dict[str, Any]:
    c.generation.resume()
    return c.generation.status()


@router.post("/generation/cancel")
def cancel(c: Container = Depends(get_container)) -> dict[str, Any]:
    c.generation.cancel_all()
    return c.generation.status()


@router.post("/generation/switch-to-local")
def switch_to_local(c: Container = Depends(get_container)) -> dict[str, Any]:
    """Continue the Colab jobs on this PC (for example while waiting long for a Colab GPU)."""
    moved = c.generation.switch_to_local()
    return {"moved": moved, **c.generation.status()}


@router.post("/generation/jobs/{job_id}/retry")
def retry(job_id: str, c: Container = Depends(get_container)) -> dict[str, Any]:
    c.generation.retry(job_id)
    return c.generation.status()


@router.delete("/generation/jobs/{job_id}")
def remove(job_id: str, c: Container = Depends(get_container)) -> dict[str, Any]:
    c.generation.remove_job(job_id)
    return c.generation.status()


@router.get("/env/check")
def env_check(deep: bool = False, c: Container = Depends(get_container)) -> dict[str, Any]:
    return check_environment(c.settings.get_all(), c.generation.engine if deep else None)


@router.post("/env/release-vram")
def release_vram(c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.generation.release_vram()


@router.get("/takes/{take_id}/audio")
def take_audio(take_id: str, c: Container = Depends(get_container)) -> FileResponse:
    path = _take_audio_path(take_id, c)
    return FileResponse(path, media_type=audio_media_type(path))


@router.get("/takes/{take_id}/waveform")
def waveform(take_id: str, response: Response, c: Container = Depends(get_container)) -> Waveform:
    response.headers["Cache-Control"] = "no-store"
    return take_waveform(
        _take_audio_path(take_id, c),
        c.paths.data_dir,
        c.paths.cache_dir,
        take_id,
        ffmpeg_path=c.settings.get_all().get("ffmpeg_path", ""),
    )


def _take_audio_path(take_id: str, c: Container) -> Path:
    with c.db.readonly() as conn:
        row = conn.execute("SELECT file_rel_path, file_deleted_at FROM takes WHERE id = ?", (take_id,)).fetchone()
    if row is None or row["file_deleted_at"]:
        raise AppError("not_found", status=404, params={"what": "take"})
    path = (c.paths.data_dir / row["file_rel_path"]).resolve()
    if not is_within(path, c.paths.data_dir) or not path.is_file():
        raise AppError("not_found", status=404, params={"what": "take_file"})
    return path


@router.get("/events")
async def events(request: Request, c: Container = Depends(get_container)) -> StreamingResponse:
    async def stream() -> AsyncIterator[str]:
        sub = c.bus.subscribe()
        try:
            yield _sse({"type": "status", "status": c.generation.status()})
            while not await request.is_disconnected():
                try:
                    event = await asyncio.wait_for(sub[1].get(), timeout=15)
                except TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                yield _sse(event)
        finally:
            c.bus.unsubscribe(sub)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})


def _sse(event: dict[str, Any]) -> str:
    return f"event: {event.get('type', 'message')}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"


# ------------------------------------------------------------------------------- Colab (C2)
@router.get("/colab/status")
def colab_status(check: bool = False, c: Container = Depends(get_container)) -> dict[str, Any]:
    """The runner's state; with ``check`` also the CLI, its version, the login and the balance."""
    from colab_runner.cli import TESTED_CLI_VERSION, ColabCli, ColabError, find_cli

    settings = c.settings.get_all()
    out: dict[str, Any] = {"runner": c.colab.snapshot(), "consented": settings["colab_consented"],
                           "tested_cli_version": TESTED_CLI_VERSION}
    if check:
        binary = find_cli(settings.get("colab_cli_path") or "")
        out["cli_found"] = binary is not None
        if binary is not None:
            cli = ColabCli(binary)
            try:
                out["cli_version"] = cli.version()
                usage = cli.usage()
                out.update({"logged_in": True, "balance": usage.balance, "rate_per_hour": usage.rate_per_hour,
                            "assignments": usage.assignments})
                if usage.balance is not None:
                    c.colab.balance = usage.balance
            except ColabError as exc:
                out["logged_in"] = exc.code != "colab_login_required" and None
                out["error"] = exc.code
    return out


@router.post("/colab/login")
def colab_login(c: Container = Depends(get_container)) -> dict[str, Any]:
    """Open a console window where the Colab CLI asks for the Google login."""
    from colab_runner.cli import find_cli, open_login_console

    binary = find_cli(c.settings.get_all().get("colab_cli_path") or "")
    if binary is None:
        raise AppError("colab_cli_missing", status=409)
    open_login_console(binary)
    return {"opened": True}


@router.post("/colab/stop")
def colab_stop(c: Container = Depends(get_container)) -> dict[str, Any]:
    """Stop the rented Colab GPU now (when nothing is generating there)."""
    current = c.generation.status().get("current") or {}
    if current.get("location") == "colab":
        raise AppError("generation_running", status=409)
    return c.colab.release(c.settings.get_all())


class JobQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: str | None = None
    job_ids: list[str] | None = Field(default=None, min_length=1, max_length=5000)
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=5000, ge=1, le=5000)


@router.post("/generation/query")
def job_query(body: JobQuery, c: Container = Depends(get_container)) -> list[dict]:
    criteria = ["kind='line'"]
    values = []
    if body.project_id is not None:
        criteria.append("project_id=?")
        values.append(body.project_id)
    if body.job_ids:
        criteria.append("id IN (" + ",".join("?" * len(body.job_ids)) + ")")
        values.extend(body.job_ids)
    with c.db.readonly() as conn:
        rows = conn.execute(
            "SELECT id,project_id,line_id,status,requested_count,done_count,error_code,created_at,finished_at,"
            "requested_count-done_count AS remaining,COALESCE(json_extract(options_json,'$.location'),'local') AS location,"
            "options_json "
            "FROM generation_jobs WHERE " + " AND ".join(criteria) + " ORDER BY queue_order,id LIMIT ? OFFSET ?",
            (*values, body.limit, body.offset)).fetchall()
        settings = c.settings.get_all() if any(r["status"] == "failed" for r in rows) else None
        out = []
        for r in rows:
            item = {k: r[k] for k in ("id", "project_id", "line_id", "status", "requested_count", "done_count",
                                      "error_code", "created_at", "finished_at", "remaining", "location")}
            conditions_valid = True
            if (r["status"] == "failed" and r["remaining"] > 0 and r["location"] == "local"
                    and r["error_code"] not in NON_RETRYABLE_ERRORS and settings is not None):
                conditions_valid = generation_preview.job_conditions_match(
                    conn, r, settings, c.paths.data_dir
                )
            if json.loads(r["options_json"]).get("model_kind") == "pdd4":
                conditions_valid = False  # Direct automation cannot retry a reviewed PDD job.
            item["can_retry"] = can_retry_job(
                status=r["status"], remaining=r["remaining"], error_code=r["error_code"],
                location=r["location"], local_only=True, conditions_valid=conditions_valid,
            )
            out.append(item)
        return out
