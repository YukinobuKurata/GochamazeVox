"""Takes, FFmpeg audio variants, adoption, reviews, and take/variant waveforms."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse

from app.api.deps import compute_waveform_response, studio_ctx
from app.api.schemas import (
    BatchProcessedVariantRequest,
    BatchSpeedVariantRequest,
    CreateProcessedVariantRequest,
    CreateSpeedVariantRequest,
    TakeReviewUpdate,
    VariantReviewUpdate,
)
from app.core.i18n import bi
from app.core.security import is_path_within_roots
from app.services.staleness_service import scan_staleness

router = APIRouter()


@router.get("/dialogue-characters/{dc_id}/takes")
def list_takes(request: Request, dc_id: str) -> list[dict[str, Any]]:
    return studio_ctx(request).repo.list_takes(dc_id)


@router.get("/takes/{take_id}/audio")
def get_take_audio(request: Request, take_id: str):
    take = studio_ctx(request).repo.get_take(take_id)
    if not take:
        raise HTTPException(status_code=404, detail=bi("Take が見つかりません。", "Take not found."))
    p = Path(take["file_path"])
    if not p.is_file():
        raise HTTPException(
            status_code=404,
            detail=bi("音声ファイルがディスク上に存在しません。", "Audio file does not exist on disk."),
        )
    return FileResponse(str(p), media_type="audio/wav", filename=p.name)


@router.patch("/takes/{take_id}/review")
def update_take_review(request: Request, take_id: str, body: TakeReviewUpdate) -> dict[str, Any]:
    updated = studio_ctx(request).repo.update_take_review(
        take_id,
        review_status=body.review_status,
        issue_tags=body.issue_tags,
        notes=body.notes,
    )
    if not updated:
        raise HTTPException(status_code=404, detail=bi("Take が見つかりません。", "Take not found."))
    return updated


@router.post("/dialogue-characters/{dc_id}/adopt/{take_id}")
def adopt_take(request: Request, dc_id: str, take_id: str) -> dict[str, Any]:
    repo = studio_ctx(request).repo
    updated = repo.select_adopted_take(dc_id, take_id)
    if not updated:
        raise HTTPException(status_code=404, detail=bi("対象の Take が見つかりません。", "Target Take not found."))
    scan_staleness(repo, dialogue_character_ids=[dc_id], sync_flags=True)
    return repo.get_dialogue_character(dc_id) or updated


@router.get("/dialogue-characters/{dc_id}/variants")
def list_variants(request: Request, dc_id: str) -> list[dict[str, Any]]:
    return studio_ctx(request).repo.list_variants(dc_id)


@router.post("/takes/{take_id}/variants/speed", status_code=201)
def create_speed_variant(
    request: Request, take_id: str, body: CreateSpeedVariantRequest
) -> dict[str, Any]:
    try:
        return studio_ctx(request).repo.create_speed_variant(
            take_id,
            post_speed=body.post_speed,
            notes=body.notes,
            adopt_after=body.adopt_after,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/projects/{project_id}/variants/speed-batch", status_code=201)
def batch_create_speed_variants(
    request: Request, project_id: str, body: BatchSpeedVariantRequest
) -> dict[str, Any]:
    try:
        return studio_ctx(request).repo.batch_create_speed_variants(
            project_id,
            body.dialogue_character_ids,
            post_speed=body.post_speed,
            source_mode=body.source_mode,
            adopt_after=body.adopt_after,
            notes=body.notes,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/takes/{take_id}/variants/process", status_code=201)
def create_processed_variant_route(
    request: Request, take_id: str, body: CreateProcessedVariantRequest
) -> dict[str, Any]:
    try:
        return studio_ctx(request).repo.create_processed_variant(
            take_id,
            post_speed=body.post_speed,
            gain_db=body.gain_db,
            normalize_lufs=body.normalize_lufs,
            trim_silence=body.trim_silence,
            trim_threshold_db=body.trim_threshold_db,
            pad_start_ms=body.pad_start_ms,
            pad_end_ms=body.pad_end_ms,
            target_sample_rate=body.target_sample_rate,
            notes=body.notes,
            adopt_after=body.adopt_after,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/projects/{project_id}/variants/process-batch", status_code=201)
def batch_create_processed_variants_route(
    request: Request, project_id: str, body: BatchProcessedVariantRequest
) -> dict[str, Any]:
    try:
        return studio_ctx(request).repo.batch_create_processed_variants(
            project_id,
            body.dialogue_character_ids,
            post_speed=body.post_speed,
            gain_db=body.gain_db,
            normalize_lufs=body.normalize_lufs,
            trim_silence=body.trim_silence,
            trim_threshold_db=body.trim_threshold_db,
            pad_start_ms=body.pad_start_ms,
            pad_end_ms=body.pad_end_ms,
            target_sample_rate=body.target_sample_rate,
            source_mode=body.source_mode,
            adopt_after=body.adopt_after,
            notes=body.notes,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/takes/{take_id}/waveform")
def get_take_waveform(
    request: Request,
    take_id: str,
    points: int = Query(default=160, ge=24, le=400),
) -> dict[str, Any]:
    ctx = studio_ctx(request)
    take = ctx.repo.get_take(take_id)
    if not take:
        raise HTTPException(status_code=404, detail=bi("Take が見つかりません。", "Take not found."))
    return compute_waveform_response(
        ctx, Path(take["file_path"]), points=points, check_within_user_data=True
    )


@router.get("/variants/{variant_id}/waveform")
def get_variant_waveform(
    request: Request,
    variant_id: str,
    points: int = Query(default=160, ge=24, le=400),
) -> dict[str, Any]:
    ctx = studio_ctx(request)
    variant = ctx.repo.get_variant(variant_id)
    if not variant:
        raise HTTPException(
            status_code=404,
            detail=bi("派生音声（AudioVariant）が見つかりません。", "AudioVariant not found."),
        )
    return compute_waveform_response(
        ctx, Path(variant["file_path"]), points=points, check_within_user_data=True
    )


@router.get("/variants/{variant_id}/audio")
def get_variant_audio(request: Request, variant_id: str):
    ctx = studio_ctx(request)
    variant = ctx.repo.get_variant(variant_id)
    if not variant:
        raise HTTPException(
            status_code=404,
            detail=bi("派生音声（AudioVariant）が見つかりません。", "AudioVariant not found."),
        )
    p = Path(variant["file_path"])
    if not is_path_within_roots(p, [ctx.paths.user_data_dir]):
        raise HTTPException(
            status_code=403,
            detail=bi("許可されていないパスへのアクセスです。", "Access to path is not allowed."),
        )
    if not p.is_file():
        raise HTTPException(
            status_code=404,
            detail=bi("派生音声ファイルがディスク上に存在しません。", "AudioVariant file does not exist on disk."),
        )
    return FileResponse(str(p), media_type="audio/wav", filename=p.name)


@router.patch("/variants/{variant_id}/review")
def update_variant_review(
    request: Request, variant_id: str, body: VariantReviewUpdate
) -> dict[str, Any]:
    updated = studio_ctx(request).repo.update_variant_review(
        variant_id,
        review_status=body.review_status,
        issue_tags=body.issue_tags,
        notes=body.notes,
    )
    if not updated:
        raise HTTPException(status_code=404, detail=bi("派生音声が見つかりません。", "AudioVariant not found."))
    return updated


@router.post("/dialogue-characters/{dc_id}/adopt-variant/{variant_id}")
def adopt_variant(request: Request, dc_id: str, variant_id: str) -> dict[str, Any]:
    repo = studio_ctx(request).repo
    updated = repo.select_adopted_variant(dc_id, variant_id)
    if not updated:
        raise HTTPException(
            status_code=404,
            detail=bi("対象の派生音声が見つかりません。", "Target AudioVariant not found."),
        )
    scan_staleness(repo, dialogue_character_ids=[dc_id], sync_flags=True)
    return repo.get_dialogue_character(dc_id) or updated


@router.delete("/variants/{variant_id}")
def delete_variant(
    request: Request, variant_id: str, delete_file: bool = Query(default=True)
) -> dict[str, Any]:
    res = studio_ctx(request).repo.delete_variant(variant_id, delete_file=delete_file)
    if not res:
        raise HTTPException(status_code=404, detail=bi("派生音声が見つかりません。", "AudioVariant not found."))
    return res
