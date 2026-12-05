"""Generation queue jobs, retake enqueueing, and SSE event stream routes."""
from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from app.api.deps import studio_ctx
from app.api.schemas import (
    EnqueueRequest,
    JobReorderRequest,
    JobUpdateRequest,
    RetakeRequest,
)
from app.core.i18n import bi

router = APIRouter()


@router.post("/jobs/validate")
def validate_jobs(request: Request, body: EnqueueRequest) -> dict[str, Any]:
    overrides = {"lora_enabled": False} if body.use_lora is False else None
    return studio_ctx(request).queue.validate_targets(body.dialogue_character_ids, overrides)


@router.post("/jobs/enqueue", status_code=201)
def enqueue_jobs(request: Request, body: EnqueueRequest) -> dict[str, Any]:
    overrides = {"lora_enabled": False} if body.use_lora is False else None
    try:
        return studio_ctx(request).queue.enqueue_batch(
            body.dialogue_character_ids,
            num_candidates=body.num_candidates,
            priority=body.priority,
            skip_invalid=body.skip_invalid,
            job_overrides=overrides,
            order_strategy=body.order_strategy,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/dialogue-characters/{dc_id}/retake", status_code=201)
def retake(request: Request, dc_id: str, body: RetakeRequest) -> dict[str, Any]:
    try:
        return studio_ctx(request).queue.enqueue_retake(
            dc_id,
            base_take_id=body.base_take_id,
            seed_mode=body.seed_mode,
            fixed_seed=body.fixed_seed,
            use_latest_preset=body.use_latest_preset,
            caption_override=body.caption_override,
            tts_text_override=body.tts_text_override,
            duration_mode=body.duration_mode,
            speed_override=body.speed_override,
            target_seconds_override=body.target_seconds_override,
            num_candidates=body.num_candidates,
            use_lora=body.use_lora,
        )
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/jobs")
def list_jobs(
    request: Request,
    limit: int = Query(default=100, ge=1, le=500),
    job_ids: list[str] | None = Query(default=None),
    project_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
) -> dict[str, Any]:
    q = studio_ctx(request).queue
    normalized_ids: list[str] | None = None
    if job_ids is not None:
        normalized_ids = []
        for raw in job_ids:
            for part in raw.split(","):
                cleaned = part.strip()
                if cleaned:
                    normalized_ids.append(cleaned)
    return {
        "summary": q.get_summary(),
        "jobs": q.list_jobs(
            limit=limit,
            job_ids=normalized_ids,
            project_id=project_id,
            status=status,
        ),
    }


@router.get("/jobs/{job_id}")
def get_job(request: Request, job_id: str) -> dict[str, Any]:
    job = studio_ctx(request).queue.get_job(job_id)
    if not job:
        raise HTTPException(
            status_code=404,
            detail=bi("ジョブが見つかりません。", "Job not found."),
        )
    return job


@router.post("/jobs/pause")
def pause_queue(request: Request) -> dict[str, Any]:
    return studio_ctx(request).queue.pause()


@router.post("/jobs/resume")
def resume_queue(request: Request) -> dict[str, Any]:
    return studio_ctx(request).queue.resume()


@router.post("/jobs/reorder")
def reorder_queued_jobs_route(
    request: Request, body: JobReorderRequest
) -> dict[str, Any]:
    jobs = studio_ctx(request).queue.reorder_queued_jobs(body.job_ids)
    return {"queued_count": len(jobs), "jobs": jobs}


@router.post("/jobs/{job_id}/cancel")
def cancel_job(request: Request, job_id: str) -> dict[str, Any]:
    try:
        res = studio_ctx(request).queue.cancel_job(job_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not res:
        raise HTTPException(status_code=404, detail=bi("ジョブが見つかりません。", "Job not found."))
    return res


@router.post("/jobs/{job_id}/retry")
def retry_job(request: Request, job_id: str) -> dict[str, Any]:
    try:
        res = studio_ctx(request).queue.retry_job(job_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not res:
        raise HTTPException(status_code=404, detail=bi("ジョブが見つかりません。", "Job not found."))
    return res


@router.patch("/jobs/{job_id}")
def update_job_priority_route(
    request: Request, job_id: str, body: JobUpdateRequest
) -> dict[str, Any]:
    try:
        res = studio_ctx(request).queue.update_job_priority(job_id, body.priority)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not res:
        raise HTTPException(status_code=404, detail=bi("ジョブが見つかりません。", "Job not found."))
    return res


@router.get("/events")
async def sse_events(request: Request) -> StreamingResponse:
    broadcaster = studio_ctx(request).broadcaster
    loop = asyncio.get_running_loop()
    q = broadcaster.subscribe(loop)

    async def _stream():
        try:
            initial = studio_ctx(request).queue.get_summary()
            yield f"event: queue_state\ndata: {json.dumps(initial, ensure_ascii=False)}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=15.0)
                    yield f"event: {msg['event']}\ndata: {json.dumps(msg['data'], ensure_ascii=False)}\n\n"
                except TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            broadcaster.unsubscribe(q)

    return StreamingResponse(
        _stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
