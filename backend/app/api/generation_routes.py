"""Generation, environment and events (docs/ARCHITECTURE.md chapter 6)."""
from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import Container, get_container
from app.core.errors import AppError
from app.core.security import is_within
from app.services.env_service import check_environment
from app.services.waveform_service import Waveform, take_waveform

router = APIRouter(prefix="/api/v1")


class JobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    line_ids: list[str] = Field(min_length=1, max_length=5000)
    count: int
    no_lora: bool = False
    base_seed: int | None = Field(default=None, ge=0, le=2**62)
    confirm_over_limit: bool = False
    respect_generate_flag: bool = True
    location: str | None = Field(default=None, max_length=20)  # None: the setting


@router.post("/generation/jobs")
def create_jobs(body: JobRequest, c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.generation.enqueue(
        body.project_id, body.line_ids, body.count, no_lora=body.no_lora, base_seed=body.base_seed,
        confirm_over_limit=body.confirm_over_limit, respect_generate_flag=body.respect_generate_flag,
        location=body.location,
    )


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
    return FileResponse(_take_audio_path(take_id, c), media_type="audio/wav")


@router.get("/takes/{take_id}/waveform")
def waveform(take_id: str, response: Response, c: Container = Depends(get_container)) -> Waveform:
    response.headers["Cache-Control"] = "no-store"
    return take_waveform(_take_audio_path(take_id, c), c.paths.data_dir, c.paths.cache_dir, take_id)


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
