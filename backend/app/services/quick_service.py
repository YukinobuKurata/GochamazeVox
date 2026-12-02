"""Quick (preset-free) synthesis service and non-destructive promotion flows."""
from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.config import SYSTEM_UNASSIGNED_FILENAME_TAG, SYSTEM_UNASSIGNED_SLUG, AppPaths
from app.core.i18n import bi
from app.core.security import (
    build_safe_filename,
    ensure_sufficient_disk_space,
    format_local_yymmdd,
    format_target_seconds_tag,
    resolve_unique_file_path,
    sanitize_filename_segment,
)
from app.db.database import dumps_json, new_id, utc_now_iso
from app.domain.config_resolver import resolve_effective_config
from app.services.dictionary_service import strip_ruby_to_subtitle
from app.services.library_service import register_audio_asset
from app.services.queue_service import GenerationQueueService
from app.services.repository import StudioRepository
from app.services.shortcut_service import ensure_projects_export_shortcut


def _build_quick_filename(text: str) -> str:
    ts = datetime.now().astimezone().strftime("%y%m%d_%H%M%S")
    subtitle = strip_ruby_to_subtitle(text)
    snippet = sanitize_filename_segment(subtitle, fallback="quick", max_length=28)
    return f"{ts}_{snippet}.wav"


def synthesize_quick(
    *,
    repo: StudioRepository,
    queue: GenerationQueueService,
    paths: AppPaths,
    text: str,
    caption: str | None = None,
    preset_id: str | None = None,
    base_model: str | None = None,
    model_precision: str | None = None,
    duration_mode: str | None = None,
    speed: float = 1.0,
    target_seconds: float | None = None,
    apply_dictionary: bool = True,
    seed: int | None = None,
) -> dict[str, Any]:
    """Synthesize a standalone quick WAV into user-data/outputs/quick/ and record history."""
    app_settings = repo.get_app_settings()
    min_free_mb = max(0, int(app_settings.get("min_free_disk_mb", 500) or 500))
    if min_free_mb > 0:
        ensure_sufficient_disk_space(paths.quick_dir, required_bytes=min_free_mb * 1024 * 1024)

    preset = repo.get_preset(preset_id) if preset_id else None
    rules, _ = (
        repo.load_effective_dictionary_rules(preset_id=preset["id"] if preset else None)
        if apply_dictionary
        else ([], set())
    )

    dc_duration_mode = duration_mode
    if dc_duration_mode is None:
        if target_seconds is not None:
            dc_duration_mode = "seconds"
        elif abs(speed - 1.0) > 1e-6:
            dc_duration_mode = "speed"
        elif preset and preset.get("duration_mode"):
            dc_duration_mode = None
        else:
            dc_duration_mode = "auto"

    job_overrides: dict[str, Any] = {}
    if base_model:
        job_overrides["base_model"] = base_model
    if model_precision:
        job_overrides["model_precision"] = model_precision

    resolved = resolve_effective_config(
        app_settings=app_settings,
        project_defaults={},
        preset=preset,
        dialogue={"text": text, "tts_text": None, "common_caption": None, "common_speed": None},
        dialogue_character={
            "tts_text": None,
            "dictionary_enabled": apply_dictionary,
            "apply_dictionary_to_manual_tts": True,
            "caption_mode": "preset_plus_character_line",
            "caption": caption,
            "duration_mode": dc_duration_mode,
            "speed": speed if abs(speed - 1.0) > 1e-6 or dc_duration_mode == "speed" else None,
            "target_seconds": target_seconds,
            "seed": seed,
        },
        dictionary_rules=rules,
        job_overrides=job_overrides or None,
    )
    if resolved.errors:
        raise ValueError("; ".join(resolved.errors))

    paths.quick_dir.mkdir(parents=True, exist_ok=True)
    out_path = resolve_unique_file_path(paths.quick_dir, _build_quick_filename(text))
    snapshot = resolved.to_snapshot_dict()
    req = queue._build_engine_request(snapshot, [out_path], app_settings, 1)
    result = queue.engine.synthesize(req)
    meta = result.files[0]

    snapshot["engine_name"] = result.engine_name
    snapshot["engine_is_mock"] = result.is_mock
    snapshot["engine_messages"] = result.messages
    snapshot["elapsed_sec"] = result.elapsed_sec
    snapshot["source"] = "quick_generation"

    record = repo.create_quick_generation(
        {
            "text": text,
            "resolved_tts_text": resolved.resolved_tts_text,
            "caption": resolved.caption,
            "base_model": resolved.base_model,
            "model_precision": resolved.model_precision,
            "file_path": meta.file_path,
            "file_size": meta.file_size,
            "duration_ms": meta.duration_ms,
            "sample_rate": meta.sample_rate,
            "channels": meta.channels,
            "used_seed": result.used_seed,
            "snapshot": snapshot,
        }
    )
    return {
        "record": record,
        "quick_dir": str(paths.quick_dir),
        "elapsed_sec": result.elapsed_sec,
        "is_mock": result.is_mock,
        "warnings": resolved.warnings,
        "applied_dictionary": resolved.dictionary_result.to_dict(),
        "messages": result.messages,
    }


def promote_quick_to_project(
    *,
    repo: StudioRepository,
    paths: AppPaths,
    quick_id: str,
    project_id: str,
    character_id: str | None = None,
    category: str = "",
) -> dict[str, Any]:
    """Promote a quick generation WAV into a project Dialogue + Take 1 (non-destructive copy)."""
    quick = repo.get_quick_generation(quick_id)
    if not quick:
        raise KeyError(bi("対象のクイック生成履歴が見つかりません。", "Quick generation record not found."))
    src_path = Path(quick["file_path"])
    if not src_path.is_file():
        raise FileNotFoundError(
            bi(
                f"音声ファイルが見つかりません: {src_path}",
                f"Audio file not found: {src_path}",
            )
        )
    project = repo.get_project(project_id)
    if not project:
        raise KeyError(bi("対象のプロジェクトが見つかりません。", "Target project not found."))

    if character_id:
        char = repo.get_character(character_id)
        if not char:
            raise KeyError(bi("対象のキャラクターが見つかりません。", "Target character not found."))
    else:
        char = repo.ensure_system_unassigned_character()

    dlg = repo.create_dialogue(
        project_id,
        {
            "text": quick["text"],
            "category": category.strip(),
            "character_ids": [char["id"]],
            "initial_caption": quick.get("caption"),
        },
    )
    dc = dlg["assignments"][0]
    dc_id = dc["id"]

    app_settings = repo.get_app_settings()
    template = app_settings.get("take_filename_template", "{line_id}_{character}_{take}.wav")
    order_idx = repo.get_dialogue_order_index(project_id, dlg["id"])
    gen_yymmdd = format_local_yymmdd()
    proj_prefix = str(project_id)[:8]

    exports_projects_dir = paths.exports_dir / "projects"
    project_dir = paths.takes_dir / project_id
    if not project_dir.exists():
        project_dir.mkdir(parents=True, exist_ok=True)
        ensure_projects_export_shortcut(project_dir, exports_projects_dir)
    session_dir = project_dir / f"{gen_yymmdd}_{proj_prefix}"
    if not session_dir.exists():
        session_dir.mkdir(parents=True, exist_ok=True)
        ensure_projects_export_shortcut(session_dir, exports_projects_dir)

    snap = dict(quick.get("snapshot") or {})
    si_active = (
        snap.get("speaker_mode") in {"ref_embed", "speaker_inversion"}
        and bool(snap.get("ref_embed"))
    )
    lora_active = bool(snap.get("lora_adapter"))
    optional_vars = {
        "Speaker Inversion": "_SI" if si_active else "",
        "LoRA": "_LoRA" if lora_active else "",
        "target_seconds": format_target_seconds_tag(
            snap.get("duration_mode") or snap.get("speed_mode"),
            snap.get("seconds") if snap.get("seconds") is not None else snap.get("target_seconds"),
        ),
        "variant": "",
    }
    char_tag = (
        SYSTEM_UNASSIGNED_FILENAME_TAG
        if char["slug"] == SYSTEM_UNASSIGNED_SLUG
        else char["slug"]
    )
    fname = build_safe_filename(
        template,
        {
            "YYMMDD": gen_yymmdd,
            "order": f"{order_idx:04d}",
            "order_num": str(order_idx),
            "project_id": proj_prefix,
            "scene_id": "scene",
            "cut_id": "cut",
            "line_id": str(dlg["external_id"] or dlg["id"][:8]),
            "character": char_tag,
            "take": "take001",
            "text": strip_ruby_to_subtitle(str(quick["text"] or "")),
        },
        default_ext=".wav",
        optional_variables=optional_vars,
    )
    dest_path = resolve_unique_file_path(session_dir, fname)
    shutil.copy2(src_path, dest_path)

    snap["dialogue_id"] = dlg["id"]
    snap["external_id"] = dlg["external_id"]
    snap["order_index"] = order_idx
    snap["text"] = dlg["text"]
    snap["character_id"] = char["id"]
    snap["character_slug"] = char["slug"]
    snap["character_name"] = char["name"]
    snap["promoted_from_quick_id"] = quick_id

    take_id = new_id()
    now = utc_now_iso()
    eff_hash = str(snap.get("effective_generation_hash") or "")
    with repo.db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO audio_takes (
                id, dialogue_character_id, job_id, take_number,
                file_path, file_size, duration_ms, sample_rate, channels,
                used_seed, snapshot_json, effective_generation_hash,
                review_status, issue_tags_json, notes, is_incomplete, created_at
            ) VALUES (?, ?, NULL, 1, ?, ?, ?, ?, ?, ?, ?, ?, 'unreviewed', '[]', ?, 0, ?)
            """,
            (
                take_id,
                dc_id,
                str(dest_path),
                int(dest_path.stat().st_size),
                int(quick["duration_ms"]),
                int(quick["sample_rate"]),
                int(quick["channels"]),
                quick.get("used_seed"),
                dumps_json(snap),
                eff_hash,
                bi("クイック生成から取り込み", "Promoted from Quick Generation"),
                now,
            ),
        )
        conn.execute(
            """
            UPDATE dialogue_characters
            SET generation_status = 'generated',
                selected_audio_type = 'take',
                selected_audio_id = ?,
                seed = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (take_id, quick.get("used_seed"), now, dc_id),
        )

    take = repo.get_take(take_id)
    updated_dlg = repo.get_dialogue(dlg["id"])
    return {
        "project_id": project_id,
        "dialogue": updated_dlg,
        "dialogue_character_id": dc_id,
        "take": take,
    }


def promote_quick_to_reference(
    *,
    repo: StudioRepository,
    paths: AppPaths,
    quick_id: str,
    character_id: str | None = None,
    apply_to_preset_id: str | None = None,
    new_character_slug: str | None = None,
    new_character_name: str | None = None,
    notes: str = "",
) -> dict[str, Any]:
    """Promote a quick generation WAV into a managed reference audio asset, optionally creating a new character or updating a preset."""
    quick = repo.get_quick_generation(quick_id)
    if not quick:
        raise KeyError(bi("対象のクイック生成履歴が見つかりません。", "Quick generation record not found."))
    src_path = Path(quick["file_path"])
    if not src_path.is_file():
        raise FileNotFoundError(
            bi(
                f"音声ファイルが見つかりません: {src_path}",
                f"Audio file not found: {src_path}",
            )
        )

    created_character: dict[str, Any] | None = None
    target_char_id = character_id
    target_preset_id = apply_to_preset_id

    if new_character_slug and new_character_name:
        created_character = repo.create_character(
            {
                "slug": new_character_slug.strip(),
                "name": new_character_name.strip(),
                "description": bi("クイック生成の参照音声から作成", "Created from Quick Generation reference audio"),
                "create_default_preset": True,
            }
        )
        target_char_id = created_character["id"]
        if created_character.get("presets"):
            target_preset_id = created_character["presets"][0]["id"]

    reg = register_audio_asset(
        repo,
        paths,
        file_path=str(src_path),
        character_id=target_char_id,
        asset_type="reference",
        storage_mode="managed",
        content_text=str(quick.get("text") or ""),
        source_info=bi("クイック生成から参照音声へ転用", "Promoted from Quick Generation"),
        notes=notes or (f"Caption: {quick['caption']}" if quick.get("caption") else ""),
    )

    updated_preset = None
    if target_preset_id:
        preset = repo.get_preset(target_preset_id)
        if not preset:
            raise KeyError(bi("適用先のプリセットが見つかりません。", "Target preset not found."))
        managed_path = reg["asset"]["file_path"]
        updated_preset = repo.update_preset(
            target_preset_id,
            {
                "speaker_mode": "ref_wav",
                "ref_audio_paths": [managed_path],
            },
        )
        if created_character:
            created_character = repo.get_character(created_character["id"])

    return {
        "asset": reg["asset"],
        "duplicate_existing": reg.get("duplicate_existing", False),
        "created_character": created_character,
        "updated_preset": updated_preset,
    }
