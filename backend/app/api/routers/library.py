"""Cross-project audio library, audio reuse links, and reference audio asset ledger routes."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse

from app.api.deps import compute_waveform_response, studio_ctx
from app.api.schemas import (
    AudioAssetCreateRequest,
    AudioAssetScanFolderRequest,
    AudioAssetUpdateRequest,
    PromoteReferenceAssetRequest,
    ReuseAudioRequest,
)
from app.core.i18n import bi
from app.services.library_service import (
    apply_audio_reuse,
    clear_audio_reuse,
    delete_audio_asset,
    find_reuse_candidates_for_dc,
    get_audio_asset,
    get_reuse_link,
    list_audio_assets,
    list_reuse_links_for_dc,
    promote_audio_to_reference_asset,
    register_audio_asset,
    scan_folder_and_register_assets,
    search_library_audio,
    update_audio_asset,
    verify_audio_assets,
)

router = APIRouter()


@router.get("/library/audio")
def search_library_audio_route(
    request: Request,
    q: str = Query(default=""),
    character_id: str | None = Query(default=None),
    preset_id: str | None = Query(default=None),
    project_id: str | None = Query(default=None),
    exclude_project_id: str | None = Query(default=None),
    category: str | None = Query(default=None),
    tag: str | None = Query(default=None),
    emotion: str | None = Query(default=None),
    review_status: str | None = Query(default=None),
    adopted_only: bool = Query(default=True),
    audio_kind: str = Query(default="all", pattern="^(all|take|variant)$"),
    min_duration_ms: int | None = Query(default=None, ge=0),
    max_duration_ms: int | None = Query(default=None, ge=0),
    min_speed: float | None = Query(default=None, gt=0.0),
    max_speed: float | None = Query(default=None, gt=0.0),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    return search_library_audio(
        studio_ctx(request).repo,
        query=q,
        character_id=character_id,
        preset_id=preset_id,
        project_id=project_id,
        exclude_project_id=exclude_project_id,
        category=category,
        tag=tag,
        emotion=emotion,
        review_status=review_status,
        adopted_only=adopted_only,
        audio_kind=audio_kind,
        min_duration_ms=min_duration_ms,
        max_duration_ms=max_duration_ms,
        min_speed=min_speed,
        max_speed=max_speed,
        limit=limit,
        offset=offset,
    )


@router.get("/library/audio/candidates")
def find_reuse_candidates_route(
    request: Request,
    dialogue_character_id: str = Query(min_length=1),
    q: str | None = Query(default=None),
    same_character_only: bool = Query(default=True),
    adopted_only: bool = Query(default=True),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    try:
        return find_reuse_candidates_for_dc(
            studio_ctx(request).repo,
            dialogue_character_id,
            query=q,
            same_character_only=same_character_only,
            adopted_only=adopted_only,
            limit=limit,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/dialogue-characters/{dc_id}/reuse-links")
def list_dc_reuse_links(request: Request, dc_id: str) -> list[dict[str, Any]]:
    return list_reuse_links_for_dc(studio_ctx(request).repo, dc_id)


@router.post("/dialogue-characters/{dc_id}/reuse-audio", status_code=201)
def apply_dc_audio_reuse(
    request: Request, dc_id: str, body: ReuseAudioRequest
) -> dict[str, Any]:
    try:
        return apply_audio_reuse(
            studio_ctx(request).repo,
            dc_id,
            source_type=body.source_type,
            source_id=body.source_id,
            notes=body.notes,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/dialogue-characters/{dc_id}/reuse-audio")
def clear_dc_audio_reuse(request: Request, dc_id: str) -> dict[str, Any]:
    try:
        return clear_audio_reuse(studio_ctx(request).repo, dc_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/reused-audio/{link_id}/audio")
def get_reused_audio_file(request: Request, link_id: str):
    ctx = studio_ctx(request)
    link = get_reuse_link(ctx.repo, link_id)
    if not link:
        raise HTTPException(
            status_code=404,
            detail=bi("再利用音声リンクが見つかりません。", "Reused audio link not found."),
        )
    p = Path(link["file_path"])
    if not p.is_file():
        raise HTTPException(
            status_code=404,
            detail=bi("再利用元の音声ファイルがディスク上に存在しません。", "Reused source audio file does not exist on disk."),
        )
    return FileResponse(str(p), media_type="audio/wav", filename=p.name)


@router.get("/reused-audio/{link_id}/waveform")
def get_reused_audio_waveform(
    request: Request,
    link_id: str,
    points: int = Query(default=160, ge=24, le=400),
) -> dict[str, Any]:
    ctx = studio_ctx(request)
    link = get_reuse_link(ctx.repo, link_id)
    if not link:
        raise HTTPException(
            status_code=404,
            detail=bi("再利用音声リンクが見つかりません。", "Reused audio link not found."),
        )
    return compute_waveform_response(ctx, Path(link["file_path"]), points=points)


@router.get("/audio-assets")
def list_audio_assets_route(
    request: Request,
    q: str = Query(default=""),
    character_id: str | None = Query(default=None),
    asset_type: str | None = Query(default=None),
    category: str | None = Query(default=None),
    missing_only: bool = Query(default=False),
) -> list[dict[str, Any]]:
    return list_audio_assets(
        studio_ctx(request).repo,
        query=q,
        character_id=character_id,
        asset_type=asset_type,
        category=category,
        missing_only=missing_only,
    )


@router.post("/audio-assets", status_code=201)
def register_audio_asset_route(
    request: Request, body: AudioAssetCreateRequest
) -> dict[str, Any]:
    st = studio_ctx(request)
    try:
        return register_audio_asset(
            st.repo,
            st.paths,
            file_path=body.file_path,
            character_id=body.character_id,
            asset_type=body.asset_type,
            storage_mode=body.storage_mode,
            content_text=body.content_text,
            category=body.category,
            emotion=body.emotion,
            acting_instruction=body.acting_instruction,
            source_info=body.source_info,
            tags=body.tags,
            notes=body.notes,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/audio-assets/scan-folder", status_code=201)
def scan_folder_assets_route(
    request: Request, body: AudioAssetScanFolderRequest
) -> dict[str, Any]:
    st = studio_ctx(request)
    try:
        return scan_folder_and_register_assets(
            st.repo,
            st.paths,
            folder_path=body.folder_path,
            character_id=body.character_id,
            asset_type=body.asset_type,
            storage_mode=body.storage_mode,
            category=body.category,
            recursive=body.recursive,
            skip_duplicates=body.skip_duplicates,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/audio-assets/verify")
def verify_audio_assets_route(request: Request) -> dict[str, Any]:
    return verify_audio_assets(studio_ctx(request).repo)


@router.post("/audio-assets/promote", status_code=201)
def promote_reference_asset_route(
    request: Request, body: PromoteReferenceAssetRequest
) -> dict[str, Any]:
    st = studio_ctx(request)
    try:
        return promote_audio_to_reference_asset(
            st.repo,
            st.paths,
            source_type=body.source_type,
            source_id=body.source_id,
            storage_mode=body.storage_mode,
            apply_to_preset_id=body.apply_to_preset_id,
            notes=body.notes,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/audio-assets/{asset_id}/audio")
def get_audio_asset_file(request: Request, asset_id: str):
    asset = get_audio_asset(studio_ctx(request).repo, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail=bi("音声素材が見つかりません。", "Audio asset not found."))
    p = Path(asset["file_path"])
    if not p.is_file():
        raise HTTPException(
            status_code=404,
            detail=bi("音声素材ファイルがディスク上に存在しません。", "Audio asset file does not exist on disk."),
        )
    return FileResponse(str(p), filename=p.name)


@router.get("/audio-assets/{asset_id}/waveform")
def get_audio_asset_waveform(
    request: Request,
    asset_id: str,
    points: int = Query(default=160, ge=24, le=400),
) -> dict[str, Any]:
    ctx = studio_ctx(request)
    asset = get_audio_asset(ctx.repo, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail=bi("音声素材が見つかりません。", "Audio asset not found."))
    return compute_waveform_response(ctx, Path(asset["file_path"]), points=points)


@router.patch("/audio-assets/{asset_id}")
def update_audio_asset_route(
    request: Request, asset_id: str, body: AudioAssetUpdateRequest
) -> dict[str, Any]:
    try:
        updated = update_audio_asset(
            studio_ctx(request).repo, asset_id, body.model_dump(exclude_unset=True)
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(status_code=404, detail=bi("音声素材が見つかりません。", "Audio asset not found."))
    return updated


@router.delete("/audio-assets/{asset_id}")
def delete_audio_asset_route(request: Request, asset_id: str) -> dict[str, Any]:
    if not delete_audio_asset(studio_ctx(request).repo, asset_id):
        raise HTTPException(status_code=404, detail=bi("音声素材が見つかりません。", "Audio asset not found."))
    return {"deleted": True}
