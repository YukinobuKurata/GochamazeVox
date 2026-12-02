"""Batch adopted-audio export & CSV/JSON manifest generator (Phase 2A)."""
from __future__ import annotations

import csv
import json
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
    sanitize_csv_cell,
    sanitize_filename_segment,
)
from app.db.database import utc_now_iso
from app.services.audio_service import format_process_tag, format_speed_tag
from app.services.dictionary_service import strip_ruby_to_subtitle
from app.services.library_service import get_reuse_link
from app.services.repository import StudioRepository

MANIFEST_SCHEMA_VERSION = 1

CSV_MANIFEST_COLUMNS: tuple[str, ...] = (
    "order_index",
    "external_id",
    "dialogue_id",
    "scene_id",
    "cut_id",
    "category",
    "character_slug",
    "character_name",
    "character_id",
    "preset_id",
    "relative_audio_path",
    "duration_ms",
    "sample_rate",
    "channels",
    "selected_audio_type",
    "take_id",
    "take_number",
    "audio_variant_id",
    "reuse_link_id",
    "reused_source_project",
    "is_adopted",
    "generated_at",
    "original_text",
    "text",
    "subtitle_text",
    "tts_text",
    "resolved_tts_text",
    "caption",
    "emotion",
    "acting_instruction",
    "duration_mode",
    "speed",
    "target_seconds",
    "post_speed",
    "source",
    "source_url",
    "citation_display_required",
    "reference_notes",
    "motion_prompt",
    "motion_prompt_ja",
    "extended_motion_prompt",
    "extended_motion_prompt_ja",
    "extra_metadata_json",
)


def _parse_iso_to_local_yymmdd(iso_str: str | None) -> str:
    if iso_str:
        try:
            dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
            return format_local_yymmdd(dt)
        except Exception:
            pass
    return format_local_yymmdd()


def _format_local_timestamp_now() -> str:
    return datetime.now().astimezone().strftime("%y%m%d_%H%M%S")


def _default_audio_export_dir(paths: AppPaths, project: dict[str, Any]) -> Path:
    ts = _format_local_timestamp_now()
    proj_prefix = str(project["id"])[:8]
    proj_name = sanitize_filename_segment(str(project.get("name") or "project"), fallback="project", max_length=60)
    return (paths.exports_dir / "audio" / f"{ts}_{proj_prefix}_{proj_name}").resolve()


def _deduplicate_planned_filename(name: str, used_lower: set[str]) -> str:
    if name.lower() not in used_lower:
        used_lower.add(name.lower())
        return name
    p = Path(name)
    stem, suffix = p.stem, p.suffix
    for idx in range(2, 10000):
        alt = f"{stem}_{idx:03d}{suffix}"
        if alt.lower() not in used_lower:
            used_lower.add(alt.lower())
            return alt
    return name


def _collect_export_plan(
    repo: StudioRepository,
    paths: AppPaths,
    project_id: str,
    *,
    selection_mode: str = "adopted_only",
    character_ids: list[str] | None = None,
    categories: list[str] | None = None,
    dialogue_character_ids: list[str] | None = None,
    filename_template: str | None = None,
    output_dir: str | None = None,
) -> dict[str, Any]:
    project = repo.get_project(project_id)
    if not project:
        raise KeyError("プロジェクトが見つかりません。")

    app_settings = repo.get_app_settings()
    template = (filename_template or "").strip() or str(
        app_settings.get("export_filename_template") or "{line_id}_{character}.wav"
    )
    target_dir = (
        Path(output_dir).expanduser().resolve()
        if output_dir and output_dir.strip()
        else _default_audio_export_dir(paths, project)
    )

    char_filter = set(character_ids) if character_ids else None
    cat_filter = set(categories) if categories else None
    dc_filter = set(dialogue_character_ids) if dialogue_character_ids else None

    dialogues = repo.list_project_dialogues(project_id)
    proj_prefix = str(project_id)[:8]

    planned_items: list[dict[str, Any]] = []
    skipped_items: list[dict[str, Any]] = []
    used_filenames: set[str] = set()

    for dlg in dialogues:
        if cat_filter is not None and dlg.get("category", "") not in cat_filter:
            continue
        order_idx = int(dlg.get("order_index") or 1)
        for a in dlg.get("assignments") or []:
            dc_id = a["id"]
            if dc_filter is not None and dc_id not in dc_filter:
                continue
            if char_filter is not None and a["character_id"] not in char_filter:
                continue

            adopted_id = a.get("selected_audio_id")
            adopted_type = a.get("selected_audio_type") or "take"
            latest_id = a.get("latest_take_id")
            chosen_type: str = "take"
            chosen_id: str | None = None
            is_adopted = False
            if selection_mode == "adopted_only":
                if adopted_id:
                    chosen_type = adopted_type
                    chosen_id = adopted_id
                    is_adopted = True
            else:
                if adopted_id:
                    chosen_type = adopted_type
                    chosen_id = adopted_id
                    is_adopted = True
                elif latest_id:
                    chosen_type = "take"
                    chosen_id = latest_id
                    is_adopted = False

            if not chosen_id:
                reason = (
                    bi("未採用（★採用音声が未選択）", "Not adopted (no ★ adopted take selected)")
                    if (a.get("take_count", 0) > 0 and selection_mode == "adopted_only")
                    else bi("未生成（Take が 0 件）", "Not generated (0 takes)")
                )
                skipped_items.append(
                    {
                        "dialogue_character_id": dc_id,
                        "order_index": order_idx,
                        "external_id": dlg.get("external_id", ""),
                        "character_name": a.get("character_name", ""),
                        "text_preview": str(dlg.get("text") or "")[:40],
                        "reason": reason,
                    }
                )
                continue

            variant: dict[str, Any] | None = None
            take: dict[str, Any] | None = None
            reuse_link: dict[str, Any] | None = None
            if chosen_type == "reuse":
                reuse_link = get_reuse_link(repo, chosen_id)
                if not reuse_link:
                    skipped_items.append(
                        {
                            "dialogue_character_id": dc_id,
                            "order_index": order_idx,
                            "external_id": dlg.get("external_id", ""),
                            "character_name": a.get("character_name", ""),
                            "text_preview": str(dlg.get("text") or "")[:40],
                            "reason": bi(
                                "再利用音声リンク（audio_reuse_links）が見つかりません",
                                "Reused audio link (audio_reuse_links) not found",
                            ),
                        }
                    )
                    continue
                if reuse_link["source_type"] == "take":
                    take = repo.get_take(reuse_link["source_id"])
                elif reuse_link["source_type"] == "variant":
                    variant = repo.get_variant(reuse_link["source_id"])
                    if variant:
                        take = repo.get_take(variant["source_take_id"])
            elif chosen_type == "variant":
                variant = repo.get_variant(chosen_id)
                if not variant:
                    skipped_items.append(
                        {
                            "dialogue_character_id": dc_id,
                            "order_index": order_idx,
                            "external_id": dlg.get("external_id", ""),
                            "character_name": a.get("character_name", ""),
                            "text_preview": str(dlg.get("text") or "")[:40],
                            "reason": bi(
                                "派生音声（AudioVariant）レコードが見つかりません",
                                "AudioVariant record not found",
                            ),
                        }
                    )
                    continue
                take = repo.get_take(variant["source_take_id"])
            else:
                take = repo.get_take(chosen_id)

            if chosen_type != "reuse" and not take:
                skipped_items.append(
                    {
                        "dialogue_character_id": dc_id,
                        "order_index": order_idx,
                        "external_id": dlg.get("external_id", ""),
                        "character_name": a.get("character_name", ""),
                        "text_preview": str(dlg.get("text") or "")[:40],
                        "reason": bi("Take レコードが見つかりません", "Take record not found"),
                    }
                )
                continue

            active_audio = (
                reuse_link
                if reuse_link is not None
                else (variant if variant is not None else take)
            )
            assert active_audio is not None
            src_path = Path(active_audio["file_path"])
            if not src_path.is_file():
                skipped_items.append(
                    {
                        "dialogue_character_id": dc_id,
                        "order_index": order_idx,
                        "external_id": dlg.get("external_id", ""),
                        "character_name": a.get("character_name", ""),
                        "text_preview": str(dlg.get("text") or "")[:40],
                        "reason": bi(
                            f"音声ファイルがディスク上に存在しません ({src_path.name})",
                            f"Audio file does not exist on disk ({src_path.name})",
                        ),
                    }
                )
                continue

            snap = (
                (take.get("snapshot") or {})
                if take is not None
                else (reuse_link.get("metadata_snapshot") or {} if reuse_link else {})
            )
            si_active = (
                snap.get("speaker_mode") in {"ref_embed", "speaker_inversion"}
                and bool(snap.get("ref_embed"))
            )
            lora_active = bool(snap.get("lora_adapter"))
            if variant is not None:
                v_params = variant.get("params") or {}
                if variant.get("variant_type") == "processed" or variant.get("post_speed") is None:
                    variant_tag = f"_{v_params.get('tag') or format_process_tag(v_params)}"
                else:
                    variant_tag = f"_{format_speed_tag(float(variant['post_speed']))}"
            elif reuse_link is not None:
                variant_tag = "_reuse"
            else:
                variant_tag = ""
            take_yymmdd = _parse_iso_to_local_yymmdd(
                active_audio.get("created_at") or (take.get("created_at") if take else None)
            )
            take_num_for_name = int(take["take_number"]) if take else 1
            raw_fname = build_safe_filename(
                template,
                {
                    "YYMMDD": take_yymmdd,
                    "order": f"{order_idx:04d}",
                    "order_num": str(order_idx),
                    "project_id": proj_prefix,
                    "scene_id": str(dlg.get("scene_id") or "scene"),
                    "cut_id": str(dlg.get("cut_id") or "cut"),
                    "line_id": str(dlg.get("external_id") or dlg["id"][:8]),
                    "character": (
                        SYSTEM_UNASSIGNED_FILENAME_TAG
                        if str(a.get("character_slug") or "") == SYSTEM_UNASSIGNED_SLUG
                        else str(a.get("character_slug") or "char")
                    ),
                    "take": f"take{take_num_for_name:03d}",
                    "text": strip_ruby_to_subtitle(str(dlg.get("text") or "")),
                },
                default_ext=".wav",
                optional_variables={
                    "Speaker Inversion": "_SI" if si_active else "",
                    "LoRA": "_LoRA" if lora_active else "",
                    "target_seconds": format_target_seconds_tag(
                        snap.get("duration_mode") or snap.get("speed_mode"),
                        snap.get("seconds") if snap.get("seconds") is not None else snap.get("target_seconds"),
                    ),
                    "variant": variant_tag,
                },
            )
            planned_fname = _deduplicate_planned_filename(raw_fname, used_filenames)

            planned_items.append(
                {
                    "dialogue": dlg,
                    "assignment": a,
                    "take": take,
                    "variant": variant,
                    "reuse_link": reuse_link,
                    "selected_audio_type": (
                        "reuse"
                        if reuse_link is not None
                        else ("variant" if variant is not None else "take")
                    ),
                    "active_audio": active_audio,
                    "snapshot": snap,
                    "source_path": str(src_path),
                    "planned_filename": planned_fname,
                    "order_index": order_idx,
                    "is_adopted": is_adopted,
                }
            )

    return {
        "project": project,
        "template": template,
        "output_dir": str(target_dir),
        "planned_items": planned_items,
        "skipped_items": skipped_items,
    }


def _build_manifest_record(item: dict[str, Any], rel_audio_path: str) -> dict[str, Any]:
    dlg = item["dialogue"]
    a = item["assignment"]
    take = item.get("take")
    variant = item.get("variant")
    reuse_link = item.get("reuse_link")
    active_audio = item.get("active_audio") or take or reuse_link or {}
    snap = item["snapshot"]
    text = str(dlg.get("text") or "")
    extra_meta = dlg.get("extra_metadata") if isinstance(dlg.get("extra_metadata"), dict) else {}
    return {
        "order_index": item["order_index"],
        "external_id": str(dlg.get("external_id") or ""),
        "dialogue_id": dlg["id"],
        "scene_id": str(dlg.get("scene_id") or ""),
        "cut_id": str(dlg.get("cut_id") or ""),
        "category": str(dlg.get("category") or ""),
        "character_slug": str(a.get("character_slug") or ""),
        "character_name": str(a.get("character_name") or ""),
        "character_id": a["character_id"],
        "preset_id": a.get("preset_id") or "",
        "relative_audio_path": rel_audio_path,
        "duration_ms": int(active_audio.get("duration_ms") or 0),
        "sample_rate": int(active_audio.get("sample_rate") or 0),
        "channels": int(active_audio.get("channels") or 1),
        "selected_audio_type": item.get("selected_audio_type") or "take",
        "take_id": take["id"] if take is not None else "",
        "take_number": int(take.get("take_number") or 0) if take is not None else 0,
        "audio_variant_id": variant["id"] if variant is not None else "",
        "reuse_link_id": reuse_link["id"] if reuse_link is not None else "",
        "reused_source_project": reuse_link["source_project_name"] if reuse_link is not None else "",
        "is_adopted": bool(item["is_adopted"]),
        "generated_at": str(active_audio.get("created_at") or (take.get("created_at") if take else "") or ""),
        "original_text": str(dlg.get("original_text") or ""),
        "text": text,
        "subtitle_text": strip_ruby_to_subtitle(text),
        "tts_text": str(a.get("tts_text") or dlg.get("tts_text") or ""),
        "resolved_tts_text": str(snap.get("resolved_tts_text") or ""),
        "caption": str(snap.get("caption") or ""),
        "emotion": str(a.get("emotion") or ""),
        "acting_instruction": str(a.get("acting_instruction") or ""),
        "duration_mode": str(snap.get("duration_mode") or "auto"),
        "speed": float(snap.get("speed") or 1.0),
        "target_seconds": snap.get("seconds") if snap.get("seconds") is not None else "",
        "post_speed": float(variant["post_speed"]) if (variant is not None and variant.get("post_speed") is not None) else "",
        "source": str(dlg.get("source") or ""),
        "source_url": str(dlg.get("source_url") or ""),
        "citation_display_required": str(dlg.get("citation_display_required") or ""),
        "reference_notes": str(dlg.get("reference_notes") or ""),
        "motion_prompt": str(dlg.get("motion_prompt") or ""),
        "motion_prompt_ja": str(dlg.get("motion_prompt_ja") or ""),
        "extended_motion_prompt": str(dlg.get("extended_motion_prompt") or ""),
        "extended_motion_prompt_ja": str(dlg.get("extended_motion_prompt_ja") or ""),
        "extra_metadata": extra_meta,
    }


def preview_project_audio_export(
    repo: StudioRepository,
    paths: AppPaths,
    project_id: str,
    **kwargs: Any,
) -> dict[str, Any]:
    plan = _collect_export_plan(repo, paths, project_id, **kwargs)
    return {
        "project_id": project_id,
        "project_name": plan["project"]["name"],
        "filename_template": plan["template"],
        "output_dir": plan["output_dir"],
        "export_count": len(plan["planned_items"]),
        "skipped_count": len(plan["skipped_items"]),
        "items": [
            {
                "order_index": it["order_index"],
                "external_id": it["dialogue"].get("external_id", ""),
                "character_name": it["assignment"].get("character_name", ""),
                "take_number": it["take"]["take_number"] if it.get("take") else 0,
                "selected_audio_type": it.get("selected_audio_type", "take"),
                "post_speed": it["variant"]["post_speed"] if it.get("variant") else None,
                "reused_source_project": it["reuse_link"]["source_project_name"] if it.get("reuse_link") else None,
                "is_adopted": it["is_adopted"],
                "duration_ms": (it.get("active_audio") or it.get("take") or {}).get("duration_ms", 0),
                "output_filename": it["planned_filename"],
            }
            for it in plan["planned_items"]
        ],
        "skipped": plan["skipped_items"],
    }


def execute_project_audio_export(
    repo: StudioRepository,
    paths: AppPaths,
    project_id: str,
    *,
    selection_mode: str = "adopted_only",
    character_ids: list[str] | None = None,
    categories: list[str] | None = None,
    dialogue_character_ids: list[str] | None = None,
    filename_template: str | None = None,
    output_dir: str | None = None,
    include_json_manifest: bool = True,
    include_csv_manifest: bool = True,
    escape_csv_formulas: bool = False,
) -> dict[str, Any]:
    plan = _collect_export_plan(
        repo,
        paths,
        project_id,
        selection_mode=selection_mode,
        character_ids=character_ids,
        categories=categories,
        dialogue_character_ids=dialogue_character_ids,
        filename_template=filename_template,
        output_dir=output_dir,
    )
    out_dir = Path(plan["output_dir"]).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    app_settings = repo.get_app_settings()
    min_free_bytes = max(0, int(app_settings.get("min_free_disk_mb", 500) or 500)) * 1024 * 1024
    est_copy_bytes = sum(
        Path(it["source_path"]).stat().st_size
        for it in plan["planned_items"]
        if Path(it["source_path"]).is_file()
    )
    ensure_sufficient_disk_space(out_dir, required_bytes=est_copy_bytes + min_free_bytes)

    manifest_items: list[dict[str, Any]] = []
    copied_pairs: list[tuple[Path, Path]] = []

    for it in plan["planned_items"]:
        src = Path(it["source_path"])
        dest = resolve_unique_file_path(out_dir, it["planned_filename"])
        shutil.copy2(str(src), str(dest))
        copied_pairs.append((src, dest))
        rel_path = dest.relative_to(out_dir).as_posix()
        manifest_items.append(_build_manifest_record(it, rel_path))

    # Verify integrity: every copied file exists and matches source byte size
    verify_errors: list[str] = []
    for src, dest in copied_pairs:
        if not dest.is_file():
            verify_errors.append(f"出力ファイルが存在しません: {dest.name}")
        elif dest.stat().st_size != src.stat().st_size:
            verify_errors.append(f"ファイルサイズが一致しません: {dest.name}")
    if len(copied_pairs) != len(manifest_items):
        verify_errors.append("出力ファイル数とマニフェスト行数が一致しません。")
    verified = len(verify_errors) == 0

    exported_at = utc_now_iso()
    manifest_json_path: str | None = None
    manifest_csv_path: str | None = None

    if include_json_manifest:
        mj_path = out_dir / "manifest.json"
        mj_payload = {
            "export_type": "irodori_audio_manifest",
            "schema_version": MANIFEST_SCHEMA_VERSION,
            "exported_at": exported_at,
            "project": {
                "id": plan["project"]["id"],
                "name": plan["project"]["name"],
                "project_type": plan["project"]["project_type"],
            },
            "filename_template": plan["template"],
            "selection_mode": selection_mode,
            "exported_count": len(manifest_items),
            "skipped_count": len(plan["skipped_items"]),
            "verified": verified,
            "items": manifest_items,
        }
        tmp_mj = mj_path.with_suffix(".json.tmp")
        tmp_mj.write_text(json.dumps(mj_payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp_mj.replace(mj_path)
        manifest_json_path = str(mj_path)

    if include_csv_manifest:
        mc_path = out_dir / "manifest.csv"
        tmp_mc = mc_path.with_suffix(".csv.tmp")
        with tmp_mc.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(CSV_MANIFEST_COLUMNS))
            writer.writeheader()
            for rec in manifest_items:
                row = {
                    k: sanitize_csv_cell(rec.get(k, ""), escape_formulas=escape_csv_formulas)
                    for k in CSV_MANIFEST_COLUMNS
                    if k != "extra_metadata_json"
                }
                row["extra_metadata_json"] = sanitize_csv_cell(
                    json.dumps(rec.get("extra_metadata") or {}, ensure_ascii=False),
                    escape_formulas=escape_csv_formulas,
                )
                writer.writerow(row)
        tmp_mc.replace(mc_path)
        manifest_csv_path = str(mc_path)

    return {
        "project_id": project_id,
        "output_dir": str(out_dir),
        "exported_count": len(manifest_items),
        "skipped_count": len(plan["skipped_items"]),
        "verified": verified,
        "verify_errors": verify_errors,
        "manifest_json_path": manifest_json_path,
        "manifest_csv_path": manifest_csv_path,
        "items": [
            {
                "order_index": m["order_index"],
                "external_id": m["external_id"],
                "character_name": m["character_name"],
                "take_number": m["take_number"],
                "relative_audio_path": m["relative_audio_path"],
                "duration_ms": m["duration_ms"],
            }
            for m in manifest_items
        ],
        "skipped": plan["skipped_items"],
    }
