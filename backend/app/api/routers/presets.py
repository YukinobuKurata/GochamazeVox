"""Characters, voice presets, and audition preview synthesis routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from app.api.deps import studio_ctx
from app.api.schemas import (
    CharacterCreate,
    CharacterReorderRequest,
    CharacterUpdate,
    PresetCreate,
    PresetImportRequest,
    PresetUpdate,
    PreviewSynthesisRequest,
)
from app.core.i18n import bi
from app.services.staleness_service import scan_staleness

router = APIRouter()

_PRESET_GEN_AFFECTING_FIELDS = {
    "base_model",
    "model_precision",
    "speaker_mode",
    "ref_audio_paths",
    "ref_latent_paths",
    "speaker_inversion_path",
    "lora_adapter_path",
    "lora_enabled",
    "base_caption",
    "duration_mode",
    "default_speed",
    "target_seconds",
    "inference_params",
    "dictionary_ids",
}


@router.get("/characters")
def list_characters(
    request: Request, include_archived: bool = False, include_system: bool = False
) -> list[dict[str, Any]]:
    return studio_ctx(request).repo.list_characters(
        include_archived=include_archived,
        include_system=include_system,
    )


@router.post("/characters", status_code=201)
def create_character(request: Request, body: CharacterCreate) -> dict[str, Any]:
    try:
        return studio_ctx(request).repo.create_character(body.model_dump())
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/characters/reorder")
def reorder_characters(request: Request, body: CharacterReorderRequest) -> list[dict[str, Any]]:
    return studio_ctx(request).repo.reorder_characters(body.character_ids)


@router.patch("/characters/{character_id}")
def update_character(request: Request, character_id: str, body: CharacterUpdate) -> dict[str, Any]:
    try:
        updated = studio_ctx(request).repo.update_character(
            character_id, body.model_dump(exclude_unset=True)
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not updated:
        raise HTTPException(status_code=404, detail=bi("キャラクターが見つかりません。", "Character not found."))
    return updated


@router.post("/characters/{character_id}/presets", status_code=201)
def create_preset(request: Request, character_id: str, body: PresetCreate) -> dict[str, Any]:
    char = studio_ctx(request).repo.get_character(character_id)
    if not char:
        raise HTTPException(status_code=404, detail=bi("キャラクターが見つかりません。", "Character not found."))
    if char.get("is_system"):
        raise HTTPException(
            status_code=400,
            detail=bi(
                "組み込みの「キャラクター指定なし」枠にはプリセットを作成できません。",
                'Cannot create presets on the built-in "No Character" slot.',
            ),
        )
    return studio_ctx(request).repo.create_preset(character_id, body.model_dump())


@router.patch("/presets/{preset_id}")
def update_preset(request: Request, preset_id: str, body: PresetUpdate) -> dict[str, Any]:
    repo = studio_ctx(request).repo
    patch = body.model_dump(exclude_unset=True)
    updated = repo.update_preset(preset_id, patch)
    if not updated:
        raise HTTPException(status_code=404, detail=bi("プリセットが見つかりません。", "Preset not found."))
    if _PRESET_GEN_AFFECTING_FIELDS.intersection(patch.keys()):
        scan_staleness(repo, preset_id=preset_id, sync_flags=True)
    return updated


@router.post("/presets/{preset_id}/duplicate", status_code=201)
def duplicate_preset(request: Request, preset_id: str) -> dict[str, Any]:
    dup = studio_ctx(request).repo.duplicate_preset(preset_id)
    if not dup:
        raise HTTPException(status_code=404, detail=bi("プリセットが見つかりません。", "Preset not found."))
    return dup


@router.delete("/presets/{preset_id}")
def delete_preset(request: Request, preset_id: str) -> dict[str, Any]:
    if not studio_ctx(request).repo.delete_preset(preset_id):
        raise HTTPException(status_code=404, detail=bi("プリセットが見つかりません。", "Preset not found."))
    return {"deleted": True}


@router.get("/presets/{preset_id}/export")
def export_preset(request: Request, preset_id: str) -> dict[str, Any]:
    exported = studio_ctx(request).repo.export_preset(preset_id)
    if not exported:
        raise HTTPException(status_code=404, detail=bi("プリセットが見つかりません。", "Preset not found."))
    return exported


@router.get("/characters/{character_id}/presets/export")
def export_character_presets(request: Request, character_id: str) -> dict[str, Any]:
    exported = studio_ctx(request).repo.export_character_presets(character_id)
    if not exported:
        raise HTTPException(status_code=404, detail=bi("キャラクターが見つかりません。", "Character not found."))
    return exported


@router.post("/characters/{character_id}/presets/import", status_code=201)
def import_character_presets(
    request: Request, character_id: str, body: PresetImportRequest
) -> dict[str, Any]:
    try:
        return studio_ctx(request).repo.import_character_presets(character_id, body.payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/preview/synthesize")
def preview_synthesize(request: Request, body: PreviewSynthesisRequest) -> dict[str, Any]:
    try:
        return studio_ctx(request).queue.synthesize_preview_sync(
            text=body.text,
            preset_id=body.preset_id,
            caption=body.caption,
            duration_mode=body.duration_mode,
            speed=body.speed,
            target_seconds=body.target_seconds,
            apply_dictionary=body.apply_dictionary,
            seed=body.seed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
