"""SQLite row-to-dict mappers shared across aggregate repositories."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from app.db.database import loads_json
from app.domain.lora_compat import (
    check_lora_model_compat,
    check_speaker_inversion_model_compat,
)


def coerce_bool(val: Any, default: bool = True) -> bool:
    if val is None:
        return default
    return bool(val)


def row_to_project(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "project_type": row["project_type"],
        "thumbnail_path": row["thumbnail_path"],
        "tags": loads_json(row["tags_json"], []),
        "default_settings": loads_json(row["default_settings_json"], {}),
        "output_dir": row["output_dir"],
        "archived": bool(row["archived"]),
        "notes": row["notes"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def row_to_character(row: sqlite3.Row) -> dict[str, Any]:
    keys = row.keys()
    return {
        "id": row["id"],
        "slug": row["slug"],
        "name": row["name"],
        "thumbnail_path": row["thumbnail_path"],
        "description": row["description"],
        "tags": loads_json(row["tags_json"], []),
        "notes": row["notes"],
        "sort_order": int(row["sort_order"]) if "sort_order" in keys else 0,
        "is_system": bool(row["is_system"]) if "is_system" in keys else False,
        "archived": bool(row["archived"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def row_to_quick_generation(row: sqlite3.Row) -> dict[str, Any]:
    fp = Path(row["file_path"])
    return {
        "id": row["id"],
        "text": row["text"],
        "resolved_tts_text": row["resolved_tts_text"],
        "caption": row["caption"],
        "base_model": row["base_model"],
        "model_precision": row["model_precision"],
        "file_path": row["file_path"],
        "file_exists": fp.is_file(),
        "file_size": int(row["file_size"] or 0),
        "duration_ms": int(row["duration_ms"] or 0),
        "sample_rate": int(row["sample_rate"] or 48000),
        "channels": int(row["channels"] or 1),
        "used_seed": row["used_seed"],
        "snapshot": loads_json(row["snapshot_json"], {}),
        "created_at": row["created_at"],
    }


def row_to_preset(row: sqlite3.Row) -> dict[str, Any]:
    ref_audio_paths = loads_json(row["ref_audio_paths_json"], [])
    ref_latent_paths = loads_json(row["ref_latent_paths_json"], [])
    si_path = row["speaker_inversion_path"]
    lora_path = row["lora_adapter_path"]

    if not ref_audio_paths:
        ref_audio_status = "unset"
    elif all(Path(p).is_file() for p in ref_audio_paths):
        ref_audio_status = "ok"
    else:
        ref_audio_status = "missing"

    if not si_path:
        si_status = "unset"
    elif Path(si_path).is_file():
        si_status = "ok" if si_path.lower().endswith(".speaker.safetensors") else "invalid_format"
    else:
        si_status = "missing"

    if not lora_path:
        lora_status = "unset"
    elif not Path(lora_path).is_dir():
        lora_status = "missing"
    elif not (Path(lora_path) / "adapter_config.json").is_file():
        lora_status = "invalid_format"
    else:
        lora_status = "ok"

    lora_enabled = coerce_bool(row["lora_enabled"], True) if "lora_enabled" in row.keys() else True
    lora_compat_status = "unset"
    if lora_status == "ok" and lora_path:
        lora_compat_status = check_lora_model_compat(
            base_model=row["base_model"],
            lora_path=lora_path,
        ).status
    si_compat_status = "unset"
    if si_status == "ok" and si_path:
        si_compat_status = check_speaker_inversion_model_compat(
            base_model=row["base_model"],
            si_path=si_path,
        ).status

    return {
        "id": row["id"],
        "character_id": row["character_id"],
        "name": row["name"],
        "is_default": bool(row["is_default"]),
        "base_model": row["base_model"],
        "model_precision": row["model_precision"],
        "speaker_mode": row["speaker_mode"],
        "ref_audio_paths": ref_audio_paths,
        "ref_latent_paths": ref_latent_paths,
        "speaker_inversion_path": si_path,
        "lora_adapter_path": lora_path,
        "lora_enabled": lora_enabled,
        "base_caption": row["base_caption"],
        "duration_mode": row["duration_mode"],
        "default_speed": row["default_speed"],
        "target_seconds": row["target_seconds"],
        "seed_mode": row["seed_mode"],
        "fixed_seed": row["fixed_seed"],
        "inference_params": loads_json(row["inference_params_json"], {}),
        "dictionary_ids": loads_json(row["dictionary_ids_json"], []),
        "notes": row["notes"],
        "archived": bool(row["archived"]),
        "version": row["version"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "file_checks": {
            "ref_audio_ok": ref_audio_status in {"unset", "ok"},
            "ref_latent_ok": all(Path(p).is_file() for p in ref_latent_paths),
            "speaker_inversion_ok": si_status in {"unset", "ok"} and si_compat_status != "mismatch",
            "lora_adapter_ok": lora_status in {"unset", "ok"} and lora_compat_status != "mismatch",
            "ref_audio_status": ref_audio_status,
            "speaker_inversion_status": si_status,
            "lora_adapter_status": lora_status,
            "lora_compat_status": lora_compat_status,
            "speaker_inversion_compat_status": si_compat_status,
        },
    }


def row_to_dialogue(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "project_id": row["project_id"],
        "external_id": row["external_id"],
        "category": row["category"],
        "original_text": row["original_text"],
        "text": row["text"],
        "tts_text": row["tts_text"],
        "original_speaker": row["original_speaker"],
        "scene_id": row["scene_id"],
        "cut_id": row["cut_id"],
        "sort_order": row["sort_order"],
        "common_caption": row["common_caption"],
        "common_speed": row["common_speed"],
        "source": row["source"],
        "source_url": row["source_url"],
        "citation_display_required": row["citation_display_required"],
        "reference_notes": row["reference_notes"],
        "motion_prompt": row["motion_prompt"],
        "motion_prompt_ja": row["motion_prompt_ja"],
        "extended_motion_prompt": row["extended_motion_prompt"],
        "extended_motion_prompt_ja": row["extended_motion_prompt_ja"],
        "extra_metadata": loads_json(row["extra_metadata_json"], {}),
        "tags": loads_json(row["tags_json"], []),
        "notes": row["notes"],
        "import_source_id": row["import_source_id"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def row_to_dc(row: sqlite3.Row) -> dict[str, Any]:
    keys = set(row.keys())
    return {
        "id": row["id"],
        "dialogue_id": row["dialogue_id"],
        "character_id": row["character_id"],
        "preset_id": row["preset_id"],
        "tts_text": row["tts_text"],
        "apply_dictionary_to_manual_tts": bool(row["apply_dictionary_to_manual_tts"]),
        "dictionary_enabled": bool(row["dictionary_enabled"]),
        "caption_mode": row["caption_mode"],
        "caption": row["caption"],
        "emotion": row["emotion"],
        "acting_instruction": row["acting_instruction"],
        "duration_mode": row["duration_mode"],
        "speed": row["speed"],
        "target_seconds": row["target_seconds"],
        "post_speed": row["post_speed"],
        "seed": row["seed"],
        "inference_params": loads_json(row["inference_params_json"], {}),
        "enabled": bool(row["enabled"]),
        "output_filename": row["output_filename"],
        "generation_status": row["generation_status"],
        "review_status": row["review_status"],
        "staleness_flags": loads_json(row["staleness_flags_json"], []),
        "staleness_ack": loads_json(row["staleness_ack_json"], {}) if "staleness_ack_json" in keys else {},
        "selected_audio_type": row["selected_audio_type"],
        "selected_audio_id": row["selected_audio_id"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def row_to_take(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "dialogue_character_id": row["dialogue_character_id"],
        "job_id": row["job_id"],
        "take_number": row["take_number"],
        "file_path": row["file_path"],
        "file_exists": Path(row["file_path"]).is_file(),
        "file_size": row["file_size"],
        "duration_ms": row["duration_ms"],
        "sample_rate": row["sample_rate"],
        "channels": row["channels"],
        "used_seed": row["used_seed"],
        "snapshot": loads_json(row["snapshot_json"], {}),
        "effective_generation_hash": row["effective_generation_hash"],
        "review_status": row["review_status"],
        "issue_tags": loads_json(row["issue_tags_json"], []),
        "notes": row["notes"],
        "is_incomplete": bool(row["is_incomplete"]),
        "created_at": row["created_at"],
    }


def row_to_variant(row: sqlite3.Row) -> dict[str, Any]:
    keys = set(row.keys())
    return {
        "id": row["id"],
        "source_take_id": row["source_take_id"],
        "dialogue_character_id": row["dialogue_character_id"],
        "variant_number": int(row["variant_number"]) if "variant_number" in keys and row["variant_number"] is not None else 1,
        "variant_type": row["variant_type"],
        "post_speed": float(row["post_speed"]) if row["post_speed"] is not None else None,
        "params": loads_json(row["params_json"], {}),
        "file_path": row["file_path"],
        "file_exists": Path(row["file_path"]).is_file(),
        "file_size": row["file_size"],
        "duration_ms": row["duration_ms"],
        "sample_rate": row["sample_rate"],
        "channels": row["channels"],
        "review_status": row["review_status"],
        "issue_tags": loads_json(row["issue_tags_json"], []) if "issue_tags_json" in keys else [],
        "notes": row["notes"],
        "created_at": row["created_at"],
        "source_take_number": int(row["source_take_number"]) if "source_take_number" in keys and row["source_take_number"] is not None else None,
        "source_duration_ms": int(row["source_duration_ms"]) if "source_duration_ms" in keys and row["source_duration_ms"] is not None else None,
    }


def row_to_job(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "batch_id": row["batch_id"],
        "project_id": row["project_id"],
        "dialogue_character_id": row["dialogue_character_id"],
        "job_kind": row["job_kind"],
        "status": row["status"],
        "priority": row["priority"],
        "queue_order": row["queue_order"],
        "num_candidates": row["num_candidates"],
        "snapshot": loads_json(row["snapshot_json"], {}),
        "effective_generation_hash": row["effective_generation_hash"],
        "error_code": row["error_code"],
        "error_message": row["error_message"],
        "error_detail": row["error_detail"],
        "started_at": row["started_at"],
        "finished_at": row["finished_at"],
        "created_at": row["created_at"],
    }


def row_to_dictionary_entry(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "dictionary_id": row["dictionary_id"],
        "surface": row["surface"],
        "reading": row["reading"],
        "category": row["category"],
        "tags": loads_json(row["tags_json"], []),
        "priority": row["priority"],
        "match_type": row["match_type"],
        "enabled": bool(row["enabled"]),
        "notes": row["notes"],
        "source": row["source"],
        "source_url": row["source_url"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def row_to_import_mapping(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "format_type": row["format_type"],
        "mapping": loads_json(row["mapping_json"], {}),
        "is_builtin": bool(row["is_builtin"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def row_to_import_source(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "project_id": row["project_id"],
        "source_type": row["source_type"],
        "source_identifier": row["source_identifier"],
        "sheet_name": row["sheet_name"],
        "sheet_gid": row["sheet_gid"],
        "cell_range": row["cell_range"],
        "metadata": loads_json(row["metadata_json"], {}),
        "last_imported_at": row["last_imported_at"],
        "created_at": row["created_at"],
    }
