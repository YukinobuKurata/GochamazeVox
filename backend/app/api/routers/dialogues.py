"""Dialogues, dialogue-character assignments, reading overrides, staleness, and bulk edit routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request

from app.api.deps import ensure_project_exists, studio_ctx
from app.api.schemas import (
    AcknowledgeStalenessRequest,
    AssignCharacterRequest,
    BulkAssignCharactersRequest,
    BulkDialogueCreate,
    BulkEditRequest,
    CategoryRenameRequest,
    DialogueCharacterUpdate,
    DialogueCreate,
    DialogueReorderRequest,
    DialogueUpdate,
    ReadingOverrideCreate,
    StalenessScanRequest,
)
from app.core.i18n import bi
from app.services.staleness_service import acknowledge_staleness_flags, scan_staleness

router = APIRouter()

_DC_GEN_AFFECTING_FIELDS = {
    "preset_id",
    "tts_text",
    "apply_dictionary_to_manual_tts",
    "dictionary_enabled",
    "caption_mode",
    "caption",
    "duration_mode",
    "speed",
    "target_seconds",
    "post_speed",
}


@router.get("/projects/{project_id}/dialogues")
def list_dialogues(request: Request, project_id: str) -> list[dict[str, Any]]:
    return studio_ctx(request).repo.list_project_dialogues(project_id)


@router.post("/projects/{project_id}/dialogues", status_code=201)
def create_dialogue(request: Request, project_id: str, body: DialogueCreate) -> dict[str, Any]:
    repo = studio_ctx(request).repo
    ensure_project_exists(repo, project_id)
    return repo.create_dialogue(project_id, body.model_dump())


@router.post("/projects/{project_id}/dialogues/bulk", status_code=201)
def create_dialogues_bulk(
    request: Request, project_id: str, body: BulkDialogueCreate
) -> dict[str, Any]:
    repo = studio_ctx(request).repo
    ensure_project_exists(repo, project_id)
    created = [repo.create_dialogue(project_id, item.model_dump()) for item in body.items]
    return {"created": created, "count": len(created)}


@router.post("/projects/{project_id}/dialogues/reorder")
def reorder_dialogues(
    request: Request, project_id: str, body: DialogueReorderRequest
) -> list[dict[str, Any]]:
    repo = studio_ctx(request).repo
    ensure_project_exists(repo, project_id)
    return repo.reorder_dialogues(project_id, body.dialogue_ids)


@router.post("/projects/{project_id}/dialogues/normalize-ids")
def normalize_dialogue_ids(
    request: Request, project_id: str, width: int = Query(default=4, ge=2, le=8)
) -> dict[str, Any]:
    repo = studio_ctx(request).repo
    ensure_project_exists(repo, project_id)
    return repo.normalize_project_dialogue_ids(project_id, width=width)


@router.post("/projects/{project_id}/categories/rename")
def rename_project_category(
    request: Request, project_id: str, body: CategoryRenameRequest
) -> dict[str, Any]:
    repo = studio_ctx(request).repo
    ensure_project_exists(repo, project_id)
    try:
        return repo.rename_project_category(
            project_id, body.old_category, body.new_category
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/dialogues/{dialogue_id}")
def update_dialogue(request: Request, dialogue_id: str, body: DialogueUpdate) -> dict[str, Any]:
    repo = studio_ctx(request).repo
    patch = body.model_dump(exclude_unset=True)
    updated = repo.update_dialogue(dialogue_id, patch)
    if not updated:
        raise HTTPException(status_code=404, detail=bi("セリフが見つかりません。", "Dialogue line not found."))
    if {"text", "tts_text", "common_caption", "common_speed"}.intersection(patch.keys()):
        scan_staleness(
            repo,
            project_id=updated["project_id"],
            dialogue_ids=[dialogue_id],
            sync_flags=True,
        )
        updated = repo.get_dialogue(dialogue_id) or updated
    return updated


@router.delete("/dialogues/{dialogue_id}")
def delete_dialogue(request: Request, dialogue_id: str) -> dict[str, Any]:
    if not studio_ctx(request).repo.delete_dialogue(dialogue_id):
        raise HTTPException(status_code=404, detail=bi("セリフが見つかりません。", "Dialogue line not found."))
    return {"deleted": True}


@router.post("/dialogues/{dialogue_id}/assignments", status_code=201)
def assign_character(
    request: Request, dialogue_id: str, body: AssignCharacterRequest
) -> dict[str, Any]:
    return studio_ctx(request).repo.assign_character_to_dialogue(
        dialogue_id, body.character_id, body.model_dump()
    )


@router.post("/projects/{project_id}/assignments/bulk", status_code=201)
def bulk_assign_characters(
    request: Request, project_id: str, body: BulkAssignCharactersRequest
) -> dict[str, Any]:
    repo = studio_ctx(request).repo
    ensure_project_exists(repo, project_id)
    return repo.bulk_assign_characters(
        project_id, body.dialogue_ids, body.character_ids
    )


@router.patch("/dialogue-characters/{dc_id}")
def update_dialogue_character(
    request: Request, dc_id: str, body: DialogueCharacterUpdate
) -> dict[str, Any]:
    repo = studio_ctx(request).repo
    patch = body.model_dump(exclude_unset=True)
    updated = repo.update_dialogue_character(dc_id, patch)
    if not updated:
        raise HTTPException(
            status_code=404,
            detail=bi("セリフ×キャラクター割当が見つかりません。", "Dialogue-character assignment not found."),
        )
    if _DC_GEN_AFFECTING_FIELDS.intersection(patch.keys()):
        scan_staleness(repo, dialogue_character_ids=[dc_id], sync_flags=True)
        updated = repo.get_dialogue_character(dc_id) or updated
    return updated


@router.delete("/dialogue-characters/{dc_id}")
def delete_dialogue_character(request: Request, dc_id: str) -> dict[str, Any]:
    if not studio_ctx(request).repo.delete_dialogue_character(dc_id):
        raise HTTPException(
            status_code=404,
            detail=bi("セリフ×キャラクター割当が見つかりません。", "Dialogue-character assignment not found."),
        )
    return {"deleted": True}


@router.get("/dialogue-characters/{dc_id}/reading-overrides")
def list_dc_reading_overrides(request: Request, dc_id: str) -> list[dict[str, Any]]:
    repo = studio_ctx(request).repo
    if not repo.get_dialogue_character(dc_id):
        raise HTTPException(
            status_code=404,
            detail=bi("セリフ×キャラクター割当が見つかりません。", "Dialogue-character assignment not found."),
        )
    return repo.list_reading_overrides_for_dc(dc_id)


@router.post("/dialogue-characters/{dc_id}/reading-override", status_code=201)
def create_dc_reading_override(
    request: Request, dc_id: str, body: ReadingOverrideCreate
) -> dict[str, Any]:
    repo = studio_ctx(request).repo
    dc = repo.get_dialogue_character(dc_id)
    if not dc:
        raise HTTPException(
            status_code=404,
            detail=bi("セリフ×キャラクター割当が見つかりません。", "Dialogue-character assignment not found."),
        )

    if body.override_type == "exclude_entry":
        if not body.excluded_entry_id:
            raise HTTPException(
                status_code=400,
                detail=bi("除外する辞書項目 ID を指定してください。", "Specify the dictionary entry ID to exclude."),
            )
        target_type = "dialogue" if body.scope == "dialogue" else "dialogue_character"
        target_id = dc["dialogue_id"] if target_type == "dialogue" else dc_id
        ov = repo.add_exclude_entry_override(
            target_type=target_type,
            target_id=target_id,
            excluded_entry_id=body.excluded_entry_id,
        )
        return {"scope": target_type, **ov}

    surface = body.surface.strip()
    reading = body.reading.strip()
    if not surface or not reading:
        raise HTTPException(
            status_code=400,
            detail=bi("表記と読み上げ用表記を入力してください。", "Enter both surface text and reading text."),
        )

    if body.scope in {"global", "dictionary"}:
        dict_id = body.dictionary_id
        if body.scope == "dictionary":
            if not dict_id or not repo.get_dictionary(dict_id):
                raise HTTPException(
                    status_code=404,
                    detail=bi("登録先の辞書が見つかりません。", "Target dictionary not found."),
                )
        elif not dict_id:
            dicts = repo.list_dictionaries()
            global_dict = next((d for d in dicts if d["scope"] == "global"), dicts[0] if dicts else None)
            if not global_dict:
                global_dict = repo.create_dictionary({"name": bi("共通辞書", "Global Dictionary"), "scope": "global"})
            dict_id = global_dict["id"]
        entry = repo.create_dictionary_entry(
            dict_id,
            {
                "surface": surface,
                "reading": reading,
                "match_type": body.match_type,
                "notes": bi("試聴画面からクイック登録", "Quick-added from audition view"),
            },
        )
        return {
            "scope": body.scope,
            "dictionary_id": dict_id,
            "entry_id": entry["id"],
            "surface": surface,
            "reading": reading,
        }

    target_type = "dialogue" if body.scope == "dialogue" else "dialogue_character"
    target_id = dc["dialogue_id"] if target_type == "dialogue" else dc_id
    ov = repo.add_reading_override(
        target_type=target_type,
        target_id=target_id,
        surface=surface,
        reading=reading,
    )
    return {"scope": target_type, **ov}


@router.delete("/reading-overrides/{override_id}")
def delete_reading_override(request: Request, override_id: str) -> dict[str, Any]:
    if not studio_ctx(request).repo.delete_reading_override(override_id):
        raise HTTPException(
            status_code=404,
            detail=bi("個別読み方指定が見つかりません。", "Reading override not found."),
        )
    return {"deleted": True}


@router.get("/dialogue-characters/{dc_id}/effective-config")
def get_effective_config(
    request: Request,
    dc_id: str,
    use_lora: bool | None = Query(default=None),
) -> dict[str, Any]:
    overrides: dict[str, Any] | None = {"lora_enabled": False} if use_lora is False else None
    try:
        resolved, ctx = studio_ctx(request).repo.resolve_for_dialogue_character(dc_id, overrides)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    snap = resolved.to_snapshot_dict()
    snap["errors"] = resolved.errors
    snap["error_codes"] = resolved.error_codes
    snap["character_name"] = ctx["character"]["name"]
    snap["character_slug"] = ctx["character"]["slug"]
    snap["preset_name"] = ctx["preset"]["name"] if ctx["preset"] else None
    return snap


@router.post("/dialogue-characters/{dc_id}/acknowledge-staleness")
def acknowledge_dc_staleness(
    request: Request, dc_id: str, body: AcknowledgeStalenessRequest
) -> dict[str, Any]:
    try:
        return acknowledge_staleness_flags(
            studio_ctx(request).repo,
            dc_id,
            flags=body.flags,
            flag=body.flag,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/projects/{project_id}/staleness/scan")
def scan_project_staleness_route(
    request: Request, project_id: str, body: StalenessScanRequest
) -> dict[str, Any]:
    repo = studio_ctx(request).repo
    ensure_project_exists(repo, project_id)
    return scan_staleness(
        repo,
        project_id=project_id,
        sync_flags=body.sync_flags,
        include_acknowledged=body.include_acknowledged,
    )


@router.get("/projects/{project_id}/staleness")
def get_project_staleness_route(
    request: Request,
    project_id: str,
    include_acknowledged: bool = Query(default=True),
    sync_flags: bool = Query(default=True),
) -> dict[str, Any]:
    repo = studio_ctx(request).repo
    ensure_project_exists(repo, project_id)
    return scan_staleness(
        repo,
        project_id=project_id,
        sync_flags=sync_flags,
        include_acknowledged=include_acknowledged,
    )


@router.post("/projects/{project_id}/bulk-edit")
def bulk_edit_project_route(
    request: Request, project_id: str, body: BulkEditRequest
) -> dict[str, Any]:
    repo = studio_ctx(request).repo
    try:
        res = repo.bulk_edit_assignments(project_id, body.model_dump())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if res["updated_dialogue_character_ids"]:
        stale = scan_staleness(
            repo,
            project_id=project_id,
            dialogue_character_ids=res["updated_dialogue_character_ids"],
            sync_flags=True,
            include_acknowledged=True,
        )
        res["staleness_summary"] = {
            "stale_count": stale["stale_count"],
            "regen_recommended_count": stale["regen_recommended_count"],
        }
    return res
