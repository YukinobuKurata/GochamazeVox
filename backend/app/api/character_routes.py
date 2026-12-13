"""API for speaker settings and their copied assets."""
from __future__ import annotations

import struct
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from app.api import work_routes
from app.api.deps import Container, get_container
from app.api.work_routes import _open_folder_in_explorer
from app.core.errors import AppError
from app.core.security import is_within
from app.services import character_assets as assets
from app.services.character_service import CharacterService, Name, SpeakerSettings

router = APIRouter(prefix="/api/v1/characters")
group_router = APIRouter(prefix="/api/v1/speaker-groups")
C = Annotated[Container, Depends(get_container)]


def service(c: C) -> CharacterService:
    return CharacterService(c.db, c.paths)


Characters = Annotated[CharacterService, Depends(service)]


class CreateSpeaker(SpeakerSettings):
    default_group_name: Name = "通常"


class GroupName(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name


class GroupPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name | None = None
    is_default: bool = False


class Order(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[str] = Field(max_length=10000)


def upload_limit(limit: int):
    async def read(request: Request) -> bytes:
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > limit:
                raise AppError("character_file_too_large", status=413)
            data.extend(chunk)
        return bytes(data)

    return read


ArchiveUpload = Annotated[bytes, Depends(upload_limit(assets.MAX_ARCHIVE_BYTES))]
AudioUpload = Annotated[bytes, Depends(upload_limit(assets.MAX_AUDIO_BYTES))]
ImageUpload = Annotated[bytes, Depends(upload_limit(assets.MAX_IMAGE_BYTES))]
InversionUpload = Annotated[bytes, Depends(upload_limit(assets.MAX_IMAGE_BYTES * 16))]


@router.get("")
def list_characters(speakers: Characters) -> list[dict[str, Any]]:
    return speakers.summary()


@router.post("", status_code=201)
def create_character(body: CreateSpeaker, speakers: Characters) -> dict[str, Any]:
    settings = SpeakerSettings.model_validate(body.model_dump(exclude={"default_group_name"}))
    return speakers.create(settings, body.default_group_name)


@router.post("/reorder")
def reorder_characters(body: Order, speakers: Characters) -> dict[str, bool]:
    speakers.reorder(body.ids)
    return {"saved": True}


@router.post("/import", status_code=201)
def import_character(data: ArchiveUpload, speakers: Characters, default_group_name: Name = "通常") -> dict[str, Any]:
    return speakers.import_archive(data, default_group_name)


@router.get("/{character_id}")
def get_character(character_id: str, speakers: Characters) -> dict[str, Any]:
    return speakers.detail(character_id)


@router.patch("/{character_id}")
def patch_character(character_id: str, body: dict[str, Any], speakers: Characters) -> dict[str, Any]:
    return speakers.patch(character_id, body)


@router.delete("/{character_id}")
def delete_character(character_id: str, speakers: Characters) -> dict[str, bool]:
    speakers.delete(character_id)
    return {"deleted": True}


@router.get("/{character_id}/export")
def export_character(character_id: str, speakers: Characters) -> Response:
    slug, data = speakers.export(character_id)
    # Legacy rows may predate slug validation.
    filename = slug if slug.isascii() and slug.isalnum() else "speaker"
    return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{filename}.speaker.zip"'})


@router.post("/{character_id}/duplicate", status_code=201)
def duplicate_character(character_id: str, speakers: Characters, default_group_name: Name = "通常") -> dict[str, Any]:
    _, data = speakers.export(character_id)
    return speakers.import_archive(data, default_group_name)


@router.post("/{character_id}/open")
def open_character_folder(character_id: str, speakers: Characters) -> dict[str, bool]:
    _open_folder_in_explorer(speakers.folder(character_id))
    return {"opened": True}


@router.get("/{character_id}/image")
def character_image(character_id: str, speakers: Characters) -> FileResponse:
    return FileResponse(speakers.image(character_id), media_type="image/png", headers={"Cache-Control": "no-cache"})


@router.put("/{character_id}/image")
def put_image(character_id: str, data: ImageUpload, speakers: Characters) -> dict[str, Any]:
    assets.check_image(data)
    return speakers.put_asset(character_id, "image", {"image.png": data})


@router.put("/{character_id}/si")
def put_inversion(character_id: str, data: InversionUpload, speakers: Characters, c: C, name: str, model: str = "") -> dict[str, Any]:
    if c.settings.get_all()["model_kind"] != "normal":
        raise AppError("character_normal_only", status=422)
    assets.check_inversion(name, data, model)
    return speakers.put_asset(character_id, "si", {name: data})


@router.put("/{character_id}/lora")
def put_lora(character_id: str, data: ArchiveUpload, speakers: Characters, c: C) -> dict[str, Any]:
    settings = c.settings.get_all()
    if settings["model_kind"] != "normal":
        raise AppError("character_normal_only", status=422)
    # Two length-prefixed JSON records followed by the weights, in a single upload.
    try:
        config_size, metadata_size = struct.unpack(">II", data[:8])
    except struct.error as exc:
        raise AppError("character_lora_invalid", status=422) from exc
    if not 0 < config_size <= 1024**2 or not 0 < metadata_size <= 1024**2 or 8 + config_size + metadata_size >= len(data):
        raise AppError("character_lora_invalid", status=422)
    end = 8 + config_size
    files = assets.check_lora({
        "adapter_config.json": data[8:end],
        "irodori_lora_metadata.json": data[end:end + metadata_size],
        "adapter_model.safetensors": data[end + metadata_size:],
    })
    return speakers.put_asset(character_id, "lora", files)


@router.delete("/{character_id}/{kind}")
def remove_asset(character_id: str, kind: Literal["image", "si", "lora"], speakers: Characters) -> dict[str, Any]:
    return speakers.remove_asset(character_id, kind)


@router.post("/{character_id}/ref-sets", status_code=201)
def add_group(character_id: str, body: GroupName, speakers: Characters) -> dict[str, Any]:
    return speakers.add_group(character_id, body.name)


@router.post("/{character_id}/ref-sets/reorder")
def reorder_groups(character_id: str, body: Order, speakers: Characters) -> dict[str, Any]:
    return speakers.reorder_groups(character_id, body.ids)


class AddVoice(BaseModel):
    """STAGE5B V-1: a trial voice or a take, into an existing group or a new one."""

    model_config = ConfigDict(extra="forbid")
    trial_id: str | None = None
    take_id: str | None = None
    group_id: str | None = None
    new_group: Name | None = None
    use_reference: bool = False


@router.post("/{character_id}/ref-sets/add-voice")
def add_voice(character_id: str, body: AddVoice, speakers: Characters, c: C) -> dict[str, Any]:
    if (body.trial_id is None) == (body.take_id is None) or (body.group_id is None) == (body.new_group is None):
        raise AppError("character_invalid", status=422)
    if body.trial_id is not None:
        table, row_id, folder, what = "trials", body.trial_id, c.paths.trials_dir, "trial"
    else:
        table, row_id, folder, what = "takes", body.take_id, c.paths.data_dir, "take"
    with c.db.readonly() as conn:
        deleted = ", file_deleted_at" if table == "takes" else ""
        row = conn.execute(f"SELECT file_rel_path, duration_sec{deleted} FROM {table} WHERE id = ?", (row_id,)).fetchone()
    if row is None or (table == "takes" and row["file_deleted_at"]):
        raise AppError("not_found", status=404, params={"what": what})
    path = (c.paths.data_dir / row["file_rel_path"]).resolve()
    if not is_within(path, folder) or not path.is_file():
        raise AppError("not_found", status=404, params={"what": f"{what}_file"})
    raw_duration = row["duration_sec"]
    duration = float(raw_duration) if raw_duration is not None and float(raw_duration) > 0 else None
    return speakers.add_voice(
        character_id, path.name, path.read_bytes(),
        duration=duration, ffmpeg_path=c.settings.get_all().get("ffmpeg_path", ""),
        group_id=body.group_id, new_group=body.new_group, use_reference=body.use_reference,
    )


@router.patch("/{character_id}/ref-sets/{group_id}")
def patch_group(character_id: str, group_id: str, body: GroupPatch, speakers: Characters) -> dict[str, Any]:
    return speakers.patch_group(character_id, group_id, body.name, body.is_default)


@router.delete("/{character_id}/ref-sets/{group_id}")
def delete_group(character_id: str, group_id: str, speakers: Characters) -> dict[str, Any]:
    return speakers.delete_group(character_id, group_id)


@router.post("/{character_id}/ref-sets/{group_id}/clips", status_code=201)
def add_clip(character_id: str, group_id: str, data: AudioUpload, speakers: Characters, name: str, duration: float | None = Query(None, gt=0, le=86400)) -> dict[str, Any]:
    return speakers.add_clip(character_id, group_id, name, data, duration)


@router.post("/{character_id}/ref-sets/{group_id}/clips/reorder")
def reorder_clips(character_id: str, group_id: str, body: Order, speakers: Characters) -> dict[str, Any]:
    return speakers.reorder_clips(character_id, group_id, body.ids)


@router.delete("/{character_id}/ref-sets/{group_id}/clips/{clip_id}")
def delete_clip(character_id: str, group_id: str, clip_id: str, speakers: Characters) -> dict[str, Any]:
    return speakers.delete_clip(character_id, group_id, clip_id)


@router.post("/{character_id}/ref-sets/{group_id}/clips/{clip_id}/reveal")
def reveal_clip(character_id: str, group_id: str, clip_id: str, speakers: Characters) -> dict[str, bool]:
    path = speakers.reference_clip_file(character_id, group_id, clip_id)
    try:
        work_routes._reveal_file_in_explorer(path)  # noqa: SLF001 - shared Explorer helper
    except OSError as exc:
        raise AppError("character_clip_reveal_failed", status=500) from exc
    return {"opened": True}


# --- Speaker groups (docs/STAGE_S.md S-3b) ---


@group_router.get("")
def list_speaker_groups(speakers: Characters) -> list[dict[str, Any]]:
    return speakers.speaker_groups()


@group_router.post("", status_code=201)
def add_speaker_group(body: GroupName, speakers: Characters) -> list[dict[str, Any]]:
    return speakers.add_speaker_group(body.name)


@group_router.post("/reorder")
def reorder_speaker_groups(body: Order, speakers: Characters) -> list[dict[str, Any]]:
    return speakers.reorder_speaker_groups(body.ids)


@group_router.patch("/{group_id}")
def rename_speaker_group(group_id: str, body: GroupName, speakers: Characters) -> list[dict[str, Any]]:
    return speakers.rename_speaker_group(group_id, body.name)


@group_router.delete("/{group_id}")
def delete_speaker_group(group_id: str, speakers: Characters) -> list[dict[str, Any]]:
    return speakers.delete_speaker_group(group_id)
