"""Normalized-hash staleness detection across script, dictionary, settings, assets, and post-processing (Phase 4A).

Design invariants (Requirements 22.1, 22.2, 22.4, 22.5):
- Compares each generated assignment's current resolved generation config against the immutable
  snapshot of its baseline Take (adopted Take — or source Take if a Variant is adopted — falling
  back to the latest Take).
- Distinguishes five flag categories:
  * `script_changed`       — dialogue/manual TTS input text changed and altered resolved TTS text
  * `dictionary_changed`   — dictionary rules / reading overrides altered resolved TTS text
  * `settings_changed`     — base_model, precision, speaker_mode, caption, speed/seconds, inference params changed
  * `asset_changed`        — reference audio / latent / Speaker Inversion / LoRA path or file mtime/size changed or missing
  * `post_process_changed` — post-processing speed setting (`post_speed`) differs from adopted audio (re-process recommended, separate from re-generate)
- Prevents unnecessary re-generation (Req 22.2):
  * Subtitle-only `text` edits when manual `tts_text` keeps `resolved_tts_text` unchanged -> NOT flagged.
  * Character display name, thumbnail, dialogue sort_order, notes, citation metadata, or other characters' settings -> NOT flagged.
- Supports per-flag or all-flag user acknowledgement persisted in `staleness_ack_json`, automatically
  re-alerting if a subsequent edit changes the relevant hash again.
"""
from __future__ import annotations

import hashlib
from typing import Any

from app.core.i18n import bi
from app.db.database import dumps_json, loads_json, utc_now_iso
from app.domain.config_resolver import file_fingerprint, resolve_effective_config
from app.services.dictionary_service import (
    SCOPE_TO_TIER,
    DictionaryRule,
    apply_dictionary_rules,
)
from app.services.repository import StudioRepository

FLAG_SCRIPT_CHANGED = "script_changed"
FLAG_DICTIONARY_CHANGED = "dictionary_changed"
FLAG_SETTINGS_CHANGED = "settings_changed"
FLAG_ASSET_CHANGED = "asset_changed"
FLAG_POST_PROCESS_CHANGED = "post_process_changed"

ALL_STALENESS_FLAGS: tuple[str, ...] = (
    FLAG_SCRIPT_CHANGED,
    FLAG_DICTIONARY_CHANGED,
    FLAG_SETTINGS_CHANGED,
    FLAG_ASSET_CHANGED,
    FLAG_POST_PROCESS_CHANGED,
)

REGEN_FLAGS = frozenset(
    {
        FLAG_SCRIPT_CHANGED,
        FLAG_DICTIONARY_CHANGED,
        FLAG_SETTINGS_CHANGED,
        FLAG_ASSET_CHANGED,
    }
)

FLAG_LABELS: dict[str, str] = {
    FLAG_SCRIPT_CHANGED: "台本変更あり",
    FLAG_DICTIONARY_CHANGED: "辞書変更あり",
    FLAG_SETTINGS_CHANGED: "設定変更あり",
    FLAG_ASSET_CHANGED: "参照素材変更あり",
    FLAG_POST_PROCESS_CHANGED: "再加工推奨",
}


def _sha256_json(payload: Any) -> str:
    return hashlib.sha256(dumps_json(payload).encode("utf-8")).hexdigest()


def _sha256_text(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _float_differs(a: Any, b: Any, tol: float = 1e-4) -> bool:
    if a is None and b is None:
        return False
    if a is None or b is None:
        return True
    try:
        return abs(float(a) - float(b)) > tol
    except (TypeError, ValueError):
        return str(a) != str(b)


def _norm_opt_str(val: Any) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    return s if s else None


def _norm_list_str(val: Any) -> list[str]:
    if not val:
        return []
    return [str(x).strip() for x in val if str(x).strip()]


def _fingerprint_changed(snap_fp: Any, cur_fp: Any) -> bool:
    if snap_fp is None and cur_fp is None:
        return False
    if snap_fp is None or cur_fp is None:
        return True
    if not isinstance(snap_fp, dict) or not isinstance(cur_fp, dict):
        return snap_fp != cur_fp
    if bool(snap_fp.get("exists")) != bool(cur_fp.get("exists")):
        return True
    if str(snap_fp.get("path") or "") != str(cur_fp.get("path") or ""):
        return True
    if snap_fp.get("size") != cur_fp.get("size"):
        return True
    if snap_fp.get("mtime_ns") != cur_fp.get("mtime_ns"):
        return True
    return False


def _compare_assets(snap: dict[str, Any], cur_snap: dict[str, Any]) -> list[dict[str, Any]]:
    """Compare reference audio / latent / SI / LoRA paths and file fingerprints."""
    diffs: list[dict[str, Any]] = []
    none_label = bi("なし", "None")
    path_fields = (
        ("ref_wav", bi("参照音声", "Reference Audio")),
        ("ref_latent", "Reference Latent"),
        ("ref_embed", "Speaker Inversion"),
        ("lora_adapter", bi("LoRA アダプター", "LoRA Adapter")),
    )
    list_fields = (
        ("ref_wavs", bi("複数参照音声", "Multiple Reference Audio")),
        ("ref_latents", bi("複数 Reference Latent", "Multiple Reference Latents")),
    )

    old_fps = snap.get("asset_fingerprints") if isinstance(snap.get("asset_fingerprints"), dict) else None
    cur_fps = cur_snap.get("asset_fingerprints") if isinstance(cur_snap.get("asset_fingerprints"), dict) else {}

    for key, label in path_fields:
        old_p = _norm_opt_str(snap.get(key))
        cur_p = _norm_opt_str(cur_snap.get(key))
        if old_p != cur_p:
            diffs.append(
                {
                    "field": key,
                    "label": label,
                    "before": old_p or none_label,
                    "after": cur_p or none_label,
                }
            )
            continue
        if old_p and old_fps is not None:
            old_fp = old_fps.get(key)
            cur_fp = cur_fps.get(key)
            if cur_fp and not cur_fp.get("exists", True):
                diffs.append(
                    {
                        "field": key,
                        "label": label,
                        "before": old_p,
                        "after": bi(f"{cur_p}（ファイル欠損）", f"{cur_p} (missing file)"),
                    }
                )
            elif old_fp is not None and _fingerprint_changed(old_fp, cur_fp):
                diffs.append(
                    {
                        "field": key,
                        "label": label,
                        "before": bi(f"{old_p}（生成時）", f"{old_p} (at generation)"),
                        "after": bi(f"{cur_p}（ファイル更新済）", f"{cur_p} (file updated)"),
                    }
                )

    for key, label in list_fields:
        old_list = _norm_list_str(snap.get(key))
        cur_list = _norm_list_str(cur_snap.get(key))
        if old_list != cur_list:
            diffs.append(
                {
                    "field": key,
                    "label": label,
                    "before": ", ".join(old_list) or none_label,
                    "after": ", ".join(cur_list) or none_label,
                }
            )
            continue
        if old_list and old_fps is not None:
            old_fp_list = old_fps.get(key) or []
            cur_fp_list = cur_fps.get(key) or []
            if len(old_fp_list) == len(cur_fp_list):
                for idx, (ofp, cfp) in enumerate(zip(old_fp_list, cur_fp_list, strict=False)):
                    if cfp and not cfp.get("exists", True):
                        diffs.append(
                            {
                                "field": key,
                                "label": f"{label} #{idx + 1}",
                                "before": old_list[idx],
                                "after": bi(f"{cur_list[idx]}（ファイル欠損）", f"{cur_list[idx]} (missing file)"),
                            }
                        )
                    elif ofp is not None and _fingerprint_changed(ofp, cfp):
                        diffs.append(
                            {
                                "field": key,
                                "label": f"{label} #{idx + 1}",
                                "before": bi(f"{old_list[idx]}（生成時）", f"{old_list[idx]} (at generation)"),
                                "after": bi(f"{cur_list[idx]}（ファイル更新済）", f"{cur_list[idx]} (file updated)"),
                            }
                        )
    return diffs


def _compare_settings(snap: dict[str, Any], cur_snap: dict[str, Any]) -> list[dict[str, Any]]:
    """Compare non-text, non-asset synthesis parameters."""
    diffs: list[dict[str, Any]] = []
    none_label = bi("なし", "None")

    str_checks = (
        ("base_model", bi("ベースモデル", "Base Model"), ""),
        ("model_precision", bi("モデル精度", "Model Precision"), "fp32"),
        ("speaker_mode", bi("話者指定方式", "Speaker Mode"), "no_ref"),
        ("caption", "Caption", None),
        ("duration_mode", bi("話速/音声長モード", "Duration Mode"), "auto"),
        ("cfg_guidance_mode", bi("CFGモード", "CFG Mode"), "independent"),
        ("t_schedule_mode", bi("Tスケジュール", "T Schedule"), "linear"),
        ("speaker_uncond_mode", bi("話者非条件モード", "Speaker Uncond Mode"), "mask"),
    )
    for key, label, default in str_checks:
        if key not in snap and key not in {"base_model", "speaker_mode", "caption", "duration_mode"}:
            continue
        old_val = _norm_opt_str(snap.get(key, default))
        cur_val = _norm_opt_str(cur_snap.get(key, default))
        if old_val != cur_val:
            diffs.append(
                {
                    "field": key,
                    "label": label,
                    "before": old_val or none_label,
                    "after": cur_val or none_label,
                }
            )

    # Duration scale / seconds depending on mode
    old_mode = str(snap.get("duration_mode") or "auto")
    cur_mode = str(cur_snap.get("duration_mode") or "auto")
    if old_mode == "seconds" or cur_mode == "seconds":
        if _float_differs(snap.get("seconds"), cur_snap.get("seconds")):
            diffs.append(
                {
                    "field": "seconds",
                    "label": bi("目標音声長（秒）", "Target Duration (s)"),
                    "before": f"{snap.get('seconds')}s" if snap.get("seconds") is not None else none_label,
                    "after": f"{cur_snap.get('seconds')}s" if cur_snap.get("seconds") is not None else none_label,
                }
            )
    if _float_differs(snap.get("duration_scale", 1.0), cur_snap.get("duration_scale", 1.0)):
        old_spd = snap.get("speed")
        cur_spd = cur_snap.get("speed")
        diffs.append(
            {
                "field": "speed",
                "label": bi("生成時話速倍率", "Generation Speed"),
                "before": f"{float(old_spd):.2f}x" if old_spd is not None else f"scale {snap.get('duration_scale')}",
                "after": f"{float(cur_spd):.2f}x" if cur_spd is not None else f"scale {cur_snap.get('duration_scale')}",
            }
        )

    num_checks = (
        ("num_steps", bi("ステップ数", "Steps")),
        ("cfg_scale_text", "CFG Text"),
        ("cfg_scale_caption", "CFG Caption"),
        ("cfg_scale_speaker", "CFG Speaker"),
        ("sway_coeff", bi("Sway係数", "Sway Coeff")),
    )
    for key, label in num_checks:
        if key not in snap:
            continue
        if _float_differs(snap.get(key), cur_snap.get(key)):
            diffs.append(
                {
                    "field": key,
                    "label": label,
                    "before": str(snap.get(key)),
                    "after": str(cur_snap.get(key)),
                }
            )

    if "trim_tail" in snap and bool(snap.get("trim_tail")) != bool(cur_snap.get("trim_tail")):
        diffs.append(
            {
                "field": "trim_tail",
                "label": bi("末尾トリム", "Trim Tail"),
                "before": str(bool(snap.get("trim_tail"))),
                "after": str(bool(cur_snap.get("trim_tail"))),
            }
        )

    return diffs


def _ack_signature_for_flag(
    flag: str,
    *,
    resolved_tts_text: str,
    effective_generation_hash: str,
    settings_sig: str,
    asset_sig: str,
    post_speed: float | None,
) -> dict[str, Any]:
    if flag in {FLAG_DICTIONARY_CHANGED, FLAG_SCRIPT_CHANGED}:
        return {
            "resolved_tts_text_sha256": _sha256_text(resolved_tts_text),
            "effective_generation_hash": effective_generation_hash,
        }
    if flag == FLAG_SETTINGS_CHANGED:
        return {
            "settings_sha256": settings_sig,
            "effective_generation_hash": effective_generation_hash,
        }
    if flag == FLAG_ASSET_CHANGED:
        return {
            "asset_sha256": asset_sig,
            "effective_generation_hash": effective_generation_hash,
        }
    if flag == FLAG_POST_PROCESS_CHANGED:
        return {
            "post_speed": round(float(post_speed), 4) if post_speed is not None else None,
        }
    return {"effective_generation_hash": effective_generation_hash}


def _is_flag_acknowledged(
    flag: str,
    ack_map: dict[str, Any],
    *,
    resolved_tts_text: str,
    effective_generation_hash: str,
    settings_sig: str,
    asset_sig: str,
    post_speed: float | None,
) -> bool:
    info = ack_map.get(flag)
    if not isinstance(info, dict):
        return False
    if flag in {FLAG_DICTIONARY_CHANGED, FLAG_SCRIPT_CHANGED}:
        return info.get("resolved_tts_text_sha256") == _sha256_text(resolved_tts_text)
    if flag == FLAG_SETTINGS_CHANGED:
        return (
            info.get("settings_sha256") == settings_sig
            or info.get("effective_generation_hash") == effective_generation_hash
        )
    if flag == FLAG_ASSET_CHANGED:
        return (
            info.get("asset_sha256") == asset_sig
            or info.get("effective_generation_hash") == effective_generation_hash
        )
    if flag == FLAG_POST_PROCESS_CHANGED:
        ack_spd = info.get("post_speed")
        return not _float_differs(ack_spd, post_speed)
    return info.get("effective_generation_hash") == effective_generation_hash


def _compute_settings_signature(cur_snap: dict[str, Any]) -> str:
    return _sha256_json(
        {
            "base_model": cur_snap.get("base_model"),
            "model_precision": cur_snap.get("model_precision"),
            "speaker_mode": cur_snap.get("speaker_mode"),
            "caption": cur_snap.get("caption"),
            "duration_mode": cur_snap.get("duration_mode"),
            "duration_scale": cur_snap.get("duration_scale"),
            "seconds": cur_snap.get("seconds"),
            "num_steps": cur_snap.get("num_steps"),
            "cfg_scale_text": cur_snap.get("cfg_scale_text"),
            "cfg_scale_caption": cur_snap.get("cfg_scale_caption"),
            "cfg_scale_speaker": cur_snap.get("cfg_scale_speaker"),
            "cfg_guidance_mode": cur_snap.get("cfg_guidance_mode"),
            "t_schedule_mode": cur_snap.get("t_schedule_mode"),
            "sway_coeff": cur_snap.get("sway_coeff"),
            "trim_tail": cur_snap.get("trim_tail"),
            "speaker_uncond_mode": cur_snap.get("speaker_uncond_mode"),
        }
    )


def _compute_asset_signature(cur_snap: dict[str, Any]) -> str:
    return _sha256_json(
        {
            "ref_wav": cur_snap.get("ref_wav"),
            "ref_wavs": cur_snap.get("ref_wavs"),
            "ref_latent": cur_snap.get("ref_latent"),
            "ref_latents": cur_snap.get("ref_latents"),
            "ref_embed": cur_snap.get("ref_embed"),
            "lora_adapter": cur_snap.get("lora_adapter"),
            "asset_fingerprints": cur_snap.get("asset_fingerprints"),
        }
    )


def scan_staleness(
    repo: StudioRepository,
    *,
    project_id: str | None = None,
    dialogue_ids: list[str] | None = None,
    dialogue_character_ids: list[str] | None = None,
    preset_id: str | None = None,
    sync_flags: bool = True,
    include_acknowledged: bool = True,
) -> dict[str, Any]:
    """Bulk-scan generated assignments for any config/script/dictionary/asset/post-process drift."""
    app_settings = repo.get_app_settings()

    with repo.db.readonly() as conn:
        if project_id:
            proj_rows = conn.execute(
                "SELECT id, name, default_settings_json FROM projects WHERE id = ?",
                (project_id,),
            ).fetchall()
        else:
            proj_rows = conn.execute(
                "SELECT id, name, default_settings_json FROM projects WHERE archived = 0"
            ).fetchall()
        if not proj_rows:
            return {
                "scanned_count": 0,
                "stale_count": 0,
                "regen_recommended_count": 0,
                "reprocess_recommended_count": 0,
                "acknowledged_count": 0,
                "counts_by_flag": {f: 0 for f in ALL_STALENESS_FLAGS},
                "affected_characters": [],
                "items": [],
            }

        proj_map = {
            r["id"]: {
                "name": r["name"],
                "default_settings": loads_json(r["default_settings_json"], {}),
            }
            for r in proj_rows
        }

        where_clauses = [
            f"d.project_id IN ({','.join('?' for _ in proj_map)})",
            "EXISTS (SELECT 1 FROM audio_takes t WHERE t.dialogue_character_id = dc.id)",
        ]
        params: list[Any] = list(proj_map.keys())

        if dialogue_ids:
            where_clauses.append(f"d.id IN ({','.join('?' for _ in dialogue_ids)})")
            params.extend(dialogue_ids)
        if dialogue_character_ids:
            where_clauses.append(f"dc.id IN ({','.join('?' for _ in dialogue_character_ids)})")
            params.extend(dialogue_character_ids)
        if preset_id:
            # Include assignments pointing explicitly to preset_id OR defaulting to its character
            pr_row = conn.execute(
                "SELECT character_id FROM character_presets WHERE id = ?", (preset_id,)
            ).fetchone()
            if pr_row:
                where_clauses.append(
                    "(dc.preset_id = ? OR (dc.preset_id IS NULL AND dc.character_id = ?))"
                )
                params.extend([preset_id, pr_row["character_id"]])
            else:
                where_clauses.append("dc.preset_id = ?")
                params.append(preset_id)

        dc_rows = conn.execute(
            f"""
            SELECT dc.id AS dc_id, dc.dialogue_id, dc.character_id, dc.preset_id,
                   dc.tts_text AS dc_tts_text, dc.apply_dictionary_to_manual_tts,
                   dc.dictionary_enabled, dc.caption_mode, dc.caption AS dc_caption,
                   dc.duration_mode AS dc_duration_mode, dc.speed AS dc_speed,
                   dc.target_seconds AS dc_target_seconds, dc.post_speed AS dc_post_speed,
                   dc.seed AS dc_seed, dc.inference_params_json AS dc_inf_json,
                   dc.selected_audio_type, dc.selected_audio_id,
                   dc.staleness_flags_json, dc.staleness_ack_json,
                   d.project_id, d.external_id, d.text AS dlg_text, d.tts_text AS dlg_tts_text,
                   d.common_caption AS dlg_common_caption, d.common_speed AS dlg_common_speed,
                   d.sort_order,
                   c.name AS character_name, c.slug AS character_slug,
                   (SELECT COUNT(*) FROM audio_takes t WHERE t.dialogue_character_id = dc.id) AS take_count
            FROM dialogue_characters dc
            JOIN dialogues d ON d.id = dc.dialogue_id
            JOIN characters c ON c.id = dc.character_id
            WHERE {' AND '.join(where_clauses)}
            ORDER BY d.project_id ASC, d.sort_order ASC, c.sort_order ASC, c.name ASC
            """,
            params,
        ).fetchall()

        if not dc_rows:
            return {
                "scanned_count": 0,
                "stale_count": 0,
                "regen_recommended_count": 0,
                "reprocess_recommended_count": 0,
                "acknowledged_count": 0,
                "counts_by_flag": {f: 0 for f in ALL_STALENESS_FLAGS},
                "affected_characters": [],
                "items": [],
            }

        # Precompute dialogue order_index per project
        dlg_order_map: dict[str, int] = {}
        seen_pids = {r["project_id"] for r in dc_rows}
        for pid in seen_pids:
            for idx, dr in enumerate(
                conn.execute(
                    "SELECT id FROM dialogues WHERE project_id = ? ORDER BY sort_order ASC, created_at ASC",
                    (pid,),
                ).fetchall(),
                start=1,
            ):
                dlg_order_map[dr["id"]] = idx

        # Bulk-load presets
        presets_by_id: dict[str, dict[str, Any]] = {}
        default_preset_by_char: dict[str, dict[str, Any]] = {}
        for pr in conn.execute(
            "SELECT * FROM character_presets WHERE archived = 0 ORDER BY is_default DESC, created_at ASC"
        ).fetchall():
            pr_dict = {
                "id": pr["id"],
                "character_id": pr["character_id"],
                "name": pr["name"],
                "is_default": bool(pr["is_default"]),
                "base_model": pr["base_model"],
                "model_precision": pr["model_precision"],
                "speaker_mode": pr["speaker_mode"],
                "ref_audio_paths": loads_json(pr["ref_audio_paths_json"], []),
                "ref_latent_paths": loads_json(pr["ref_latent_paths_json"], []),
                "speaker_inversion_path": pr["speaker_inversion_path"],
                "lora_adapter_path": pr["lora_adapter_path"],
                "lora_enabled": bool(pr["lora_enabled"]) if "lora_enabled" in pr.keys() else True,
                "base_caption": pr["base_caption"],
                "duration_mode": pr["duration_mode"],
                "default_speed": float(pr["default_speed"]),
                "target_seconds": pr["target_seconds"],
                "seed_mode": pr["seed_mode"],
                "fixed_seed": pr["fixed_seed"],
                "inference_params": loads_json(pr["inference_params_json"], {}),
                "dictionary_ids": loads_json(pr["dictionary_ids_json"], []),
            }
            presets_by_id[pr["id"]] = pr_dict
            if pr["character_id"] not in default_preset_by_char:
                default_preset_by_char[pr["character_id"]] = pr_dict

        # Bulk-load dictionaries, entries, assignments, overrides
        dict_rows = conn.execute(
            "SELECT * FROM dictionaries WHERE enabled = 1 AND archived = 0 ORDER BY priority ASC"
        ).fetchall()
        dicts_by_id = {r["id"]: r for r in dict_rows}
        global_dict_ids = [r["id"] for r in dict_rows if r["scope"] == "global"]

        entries_by_dict: dict[str, list[Any]] = {}
        for er in conn.execute("SELECT * FROM dictionary_entries WHERE enabled = 1").fetchall():
            entries_by_dict.setdefault(er["dictionary_id"], []).append(er)

        assigns_by_target: dict[tuple[str, str], list[tuple[str, int]]] = {}
        for ar in conn.execute(
            "SELECT dictionary_id, target_type, target_id, priority FROM dictionary_assignments WHERE enabled = 1"
        ).fetchall():
            assigns_by_target.setdefault((ar["target_type"], ar["target_id"]), []).append(
                (ar["dictionary_id"], int(ar["priority"]))
            )

        overrides_by_target: dict[tuple[str, str], list[Any]] = {}
        for ov in conn.execute("SELECT * FROM reading_overrides WHERE enabled = 1").fetchall():
            overrides_by_target.setdefault((ov["target_type"], ov["target_id"]), []).append(ov)

        # Bulk-load takes and variants
        dc_ids = [r["dc_id"] for r in dc_rows]
        dc_ph = ",".join("?" for _ in dc_ids)
        variants_by_id: dict[str, Any] = {}
        for vr in conn.execute(
            f"SELECT id, source_take_id, post_speed, variant_type FROM audio_variants WHERE dialogue_character_id IN ({dc_ph})",
            dc_ids,
        ).fetchall():
            variants_by_id[vr["id"]] = vr

        takes_by_id: dict[str, Any] = {}
        latest_take_by_dc: dict[str, Any] = {}
        for tr in conn.execute(
            f"SELECT id, dialogue_character_id, take_number, snapshot_json, effective_generation_hash FROM audio_takes WHERE dialogue_character_id IN ({dc_ph}) ORDER BY take_number DESC",
            dc_ids,
        ).fetchall():
            takes_by_id[tr["id"]] = tr
            if tr["dialogue_character_id"] not in latest_take_by_dc:
                latest_take_by_dc[tr["dialogue_character_id"]] = tr

    base_rules_cache: dict[tuple[str, str | None], list[DictionaryRule]] = {}

    def _get_base_rules(pid: str, pr_dict: dict[str, Any] | None) -> list[DictionaryRule]:
        pr_id = pr_dict["id"] if pr_dict else None
        cache_key = (pid, pr_id)
        if cache_key in base_rules_cache:
            return base_rules_cache[cache_key]

        active_dicts: dict[str, tuple[int, int]] = {}

        def _reg(did: str, tier: int, dprio: int) -> None:
            if did not in dicts_by_id:
                return
            prev = active_dicts.get(did)
            if prev is None or (tier, dprio) < prev:
                active_dicts[did] = (tier, dprio)

        for did in global_dict_ids:
            _reg(did, SCOPE_TO_TIER["global"], int(dicts_by_id[did]["priority"]))

        for did, prio in assigns_by_target.get(("project", pid), []):
            d = dicts_by_id.get(did)
            if d is not None and d["scope"] in {"project", "domain"}:
                _reg(did, SCOPE_TO_TIER[d["scope"]], prio)

        if pr_dict and pr_id:
            assigned_pr: set[str] = set()
            for did, prio in assigns_by_target.get(("preset", pr_id), []):
                d = dicts_by_id.get(did)
                if d is not None and d["scope"] in {"character", "domain"}:
                    assigned_pr.add(did)
                    _reg(did, SCOPE_TO_TIER[d["scope"]], prio)
            for did in pr_dict.get("dictionary_ids") or []:
                if did in assigned_pr:
                    continue
                d = dicts_by_id.get(did)
                if d is not None and d["scope"] in {"character", "domain"}:
                    _reg(did, SCOPE_TO_TIER[d["scope"]], int(d["priority"]))

        built: list[DictionaryRule] = []
        for did, (tier, dprio) in active_dicts.items():
            d = dicts_by_id[did]
            for e in entries_by_dict.get(did, []):
                built.append(
                    DictionaryRule(
                        entry_id=e["id"],
                        dictionary_id=did,
                        dictionary_name=d["name"],
                        dictionary_version=int(d["version"]),
                        surface=e["surface"],
                        reading=e["reading"],
                        tier=tier,
                        priority=int(e["priority"]),
                        match_type=e["match_type"],
                        dict_priority=dprio,
                    )
                )
        base_rules_cache[cache_key] = built
        return built

    flag_updates: list[tuple[str, str]] = []
    items: list[dict[str, Any]] = []
    counts_by_flag: dict[str, int] = {f: 0 for f in ALL_STALENESS_FLAGS}
    char_counts: dict[str, dict[str, Any]] = {}
    stale_count = 0
    regen_count = 0
    reprocess_count = 0
    acknowledged_count = 0

    for row in dc_rows:
        dc_id = row["dc_id"]
        pid = row["project_id"]
        pr_dict = (
            presets_by_id.get(row["preset_id"])
            if row["preset_id"]
            else default_preset_by_char.get(row["character_id"])
        )

        # Resolve baseline Take & adopted Variant (if any)
        sel_id = row["selected_audio_id"]
        sel_type = row["selected_audio_type"] or "take"
        has_adopted = bool(sel_id)
        adopted_variant = variants_by_id.get(sel_id) if (sel_id and sel_type == "variant") else None
        baseline_take = None
        if sel_id:
            if sel_type == "variant":
                if adopted_variant:
                    baseline_take = takes_by_id.get(adopted_variant["source_take_id"])
            else:
                baseline_take = takes_by_id.get(sel_id)
        if baseline_take is None:
            baseline_take = latest_take_by_dc.get(dc_id)
        if baseline_take is None:
            continue

        snap = loads_json(baseline_take["snapshot_json"], {})
        base_hash = str(baseline_take["effective_generation_hash"] or snap.get("effective_generation_hash") or "")

        rules = list(_get_base_rules(pid, pr_dict))
        excluded: set[str] = set()
        for ttype, tid, tier in (("dialogue", row["dialogue_id"], 2), ("dialogue_character", dc_id, 1)):
            for ov in overrides_by_target.get((ttype, tid), []):
                if ov["override_type"] == "exclude_entry" and ov["excluded_entry_id"]:
                    excluded.add(ov["excluded_entry_id"])
                elif ov["override_type"] == "replace" and ov["surface"]:
                    rules.append(
                        DictionaryRule(
                            entry_id=f"override:{ov['id']}",
                            dictionary_id=f"override:{ttype}",
                            dictionary_name=(
                                bi("このセリフ×キャラ固有上書き", "Line × Character Override")
                                if ttype == "dialogue_character"
                                else bi("このセリフ共通上書き", "Line Common Override")
                            ),
                            dictionary_version=1,
                            surface=ov["surface"],
                            reading=ov["reading"],
                            tier=tier,
                            priority=1,
                            match_type="exact",
                            dict_priority=1,
                        )
                    )

        dlg_dict = {
            "text": row["dlg_text"],
            "tts_text": row["dlg_tts_text"],
            "common_caption": row["dlg_common_caption"],
            "common_speed": row["dlg_common_speed"],
        }
        dc_dict = {
            "tts_text": row["dc_tts_text"],
            "apply_dictionary_to_manual_tts": bool(row["apply_dictionary_to_manual_tts"]),
            "dictionary_enabled": bool(row["dictionary_enabled"]),
            "caption_mode": row["caption_mode"],
            "caption": row["dc_caption"],
            "duration_mode": row["dc_duration_mode"],
            "speed": row["dc_speed"],
            "target_seconds": row["dc_target_seconds"],
            "seed": row["dc_seed"],
            "inference_params": loads_json(row["dc_inf_json"], {}),
        }

        resolved = resolve_effective_config(
            app_settings=app_settings,
            project_defaults=proj_map[pid]["default_settings"],
            preset=pr_dict,
            dialogue=dlg_dict,
            dialogue_character=dc_dict,
            dictionary_rules=rules,
            excluded_entry_ids=excluded,
        )
        cur_snap = resolved.to_snapshot_dict()

        detected_flags: list[str] = []
        diffs: list[dict[str, Any]] = []

        # Fast-path check for generation hash; still check post_speed separately
        gen_hash_same = bool(base_hash) and (base_hash == resolved.effective_generation_hash)
        if not gen_hash_same:
            before_resolved = str(snap.get("resolved_tts_text") or "")
            after_resolved = resolved.resolved_tts_text
            before_input = str(snap.get("input_text_before_dict") or before_resolved)
            after_input = resolved.input_text_before_dict

            if after_resolved != before_resolved:
                if after_input != before_input:
                    detected_flags.append(FLAG_SCRIPT_CHANGED)
                    diffs.append(
                        {
                            "flag": FLAG_SCRIPT_CHANGED,
                            "field": "resolved_tts_text",
                            "label": bi("読み上げテキスト（台本変更）", "TTS Reading Text (Script Changed)"),
                            "before": before_resolved,
                            "after": after_resolved,
                        }
                    )
                    # Check whether dictionary rules ALSO changed on the original input
                    dict_on_old = apply_dictionary_rules(
                        before_input,
                        rules,
                        excluded_entry_ids=excluded,
                        enabled=bool(dc_dict["dictionary_enabled"]),
                    )
                    if dict_on_old.resolved_text != before_resolved:
                        detected_flags.append(FLAG_DICTIONARY_CHANGED)
                else:
                    detected_flags.append(FLAG_DICTIONARY_CHANGED)
                    diffs.append(
                        {
                            "flag": FLAG_DICTIONARY_CHANGED,
                            "field": "resolved_tts_text",
                            "label": bi("読み上げテキスト（辞書変更）", "TTS Reading Text (Dictionary Changed)"),
                            "before": before_resolved,
                            "after": after_resolved,
                        }
                    )

            setting_diffs = _compare_settings(snap, cur_snap)
            if setting_diffs:
                detected_flags.append(FLAG_SETTINGS_CHANGED)
                for sd in setting_diffs:
                    diffs.append({"flag": FLAG_SETTINGS_CHANGED, **sd})

            asset_diffs = _compare_assets(snap, cur_snap)
            if asset_diffs:
                detected_flags.append(FLAG_ASSET_CHANGED)
                for ad in asset_diffs:
                    diffs.append({"flag": FLAG_ASSET_CHANGED, **ad})

        # Post-processing drift check (separate from synthesis regeneration)
        dc_post_speed = row["dc_post_speed"]
        if dc_post_speed is not None and abs(float(dc_post_speed) - 1.0) > 1e-4:
            if adopted_variant is not None:
                v_spd = adopted_variant["post_speed"]
                if _float_differs(v_spd, dc_post_speed):
                    detected_flags.append(FLAG_POST_PROCESS_CHANGED)
                    diffs.append(
                        {
                            "flag": FLAG_POST_PROCESS_CHANGED,
                            "field": "post_speed",
                            "label": bi("後処理話速（再加工推奨）", "Post-Processing Speed (Reprocess Recommended)"),
                            "before": f"{float(v_spd):.2f}x" if v_spd is not None else bi("元音声(1.00x)", "Original (1.00x)"),
                            "after": f"{float(dc_post_speed):.2f}x",
                        }
                    )
            else:
                detected_flags.append(FLAG_POST_PROCESS_CHANGED)
                diffs.append(
                    {
                        "flag": FLAG_POST_PROCESS_CHANGED,
                        "field": "post_speed",
                        "label": bi("後処理話速（再加工推奨）", "Post-Processing Speed (Reprocess Recommended)"),
                        "before": bi("元音声 (1.00x)", "Original (1.00x)"),
                        "after": f"{float(dc_post_speed):.2f}x",
                    }
                )

        # Evaluate user acknowledgements per flag
        existing_flags: list[str] = loads_json(row["staleness_flags_json"], [])
        ack_map: dict[str, Any] = loads_json(row["staleness_ack_json"], {})
        settings_sig = _compute_settings_signature(cur_snap)
        asset_sig = _compute_asset_signature(cur_snap)

        active_flags: list[str] = []
        acknowledged_flags: list[str] = []
        for f in detected_flags:
            if _is_flag_acknowledged(
                f,
                ack_map,
                resolved_tts_text=resolved.resolved_tts_text,
                effective_generation_hash=resolved.effective_generation_hash,
                settings_sig=settings_sig,
                asset_sig=asset_sig,
                post_speed=dc_post_speed,
            ):
                acknowledged_flags.append(f)
            else:
                active_flags.append(f)

        # Preserve any unknown/custom flags outside ALL_STALENESS_FLAGS if ever present
        preserved_other = [f for f in existing_flags if f not in ALL_STALENESS_FLAGS]
        desired_flags = [*preserved_other, *active_flags]
        if desired_flags != existing_flags:
            flag_updates.append((dumps_json(desired_flags), dc_id))

        if detected_flags:
            is_fully_ack = len(active_flags) == 0
            if is_fully_ack:
                acknowledged_count += 1
            else:
                stale_count += 1
                if any(f in REGEN_FLAGS for f in active_flags):
                    regen_count += 1
                if FLAG_POST_PROCESS_CHANGED in active_flags:
                    reprocess_count += 1
                for f in active_flags:
                    counts_by_flag[f] = counts_by_flag.get(f, 0) + 1
                cc = char_counts.setdefault(
                    row["character_id"],
                    {
                        "character_id": row["character_id"],
                        "character_name": row["character_name"],
                        "count": 0,
                    },
                )
                cc["count"] += 1

            if include_acknowledged or not is_fully_ack:
                items.append(
                    {
                        "project_id": pid,
                        "project_name": proj_map[pid]["name"],
                        "dialogue_id": row["dialogue_id"],
                        "external_id": row["external_id"],
                        "order_index": dlg_order_map.get(row["dialogue_id"], 1),
                        "dialogue_character_id": dc_id,
                        "character_id": row["character_id"],
                        "character_slug": row["character_slug"],
                        "character_name": row["character_name"],
                        "text": row["dlg_text"],
                        "flags": active_flags,
                        "detected_flags": detected_flags,
                        "acknowledged_flags": acknowledged_flags,
                        "acknowledged": is_fully_ack,
                        "needs_regeneration": any(f in REGEN_FLAGS for f in active_flags),
                        "needs_reprocess": FLAG_POST_PROCESS_CHANGED in active_flags,
                        "diffs": diffs,
                        "take_count": int(row["take_count"]),
                        "has_adopted": has_adopted,
                        "baseline_take_number": int(baseline_take["take_number"]),
                    }
                )

    if sync_flags and flag_updates:
        now = utc_now_iso()
        with repo.db.transaction() as conn:
            for flags_json, dc_id in flag_updates:
                conn.execute(
                    "UPDATE dialogue_characters SET staleness_flags_json = ?, updated_at = ? WHERE id = ?",
                    (flags_json, now, dc_id),
                )

    return {
        "scanned_count": len(dc_rows),
        "stale_count": stale_count,
        "regen_recommended_count": regen_count,
        "reprocess_recommended_count": reprocess_count,
        "acknowledged_count": acknowledged_count,
        "counts_by_flag": counts_by_flag,
        "affected_characters": list(char_counts.values()),
        "items": items,
    }


def acknowledge_staleness_flags(
    repo: StudioRepository,
    dc_id: str,
    *,
    flags: list[str] | None = None,
    flag: str | None = None,
) -> dict[str, Any]:
    """Acknowledge one, several, or all active staleness flags for an assignment."""
    resolved, ctx = repo.resolve_for_dialogue_character(dc_id)
    dc = ctx["dialogue_character"]
    existing_flags: list[str] = list(dc.get("staleness_flags") or [])

    if flags is not None:
        target_flags = list(flags)
    elif flag == "all" or flag is None:
        target_flags = existing_flags or list(ALL_STALENESS_FLAGS)
    else:
        target_flags = [flag]

    cur_snap = resolved.to_snapshot_dict()
    settings_sig = _compute_settings_signature(cur_snap)
    asset_sig = _compute_asset_signature(cur_snap)
    now = utc_now_iso()

    ack = dict(dc.get("staleness_ack") or {})
    for f in target_flags:
        sig = _ack_signature_for_flag(
            f,
            resolved_tts_text=resolved.resolved_tts_text,
            effective_generation_hash=resolved.effective_generation_hash,
            settings_sig=settings_sig,
            asset_sig=asset_sig,
            post_speed=dc.get("post_speed"),
        )
        sig["acknowledged_at"] = now
        ack[f] = sig

    target_set = set(target_flags)
    remaining_flags = [f for f in existing_flags if f not in target_set]
    with repo.db.transaction() as conn:
        conn.execute(
            """
            UPDATE dialogue_characters
            SET staleness_flags_json = ?, staleness_ack_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (dumps_json(remaining_flags), dumps_json(ack), now, dc_id),
        )
    updated = repo.get_dialogue_character(dc_id)
    assert updated is not None
    return updated


def compute_asset_fingerprints_snapshot(snap: dict[str, Any]) -> dict[str, Any]:
    """Helper exposed for tests/diagnostics to inspect current fingerprints for a snapshot."""
    return {
        "ref_wav": file_fingerprint(snap.get("ref_wav")),
        "ref_wavs": [file_fingerprint(p) for p in (snap.get("ref_wavs") or [])],
        "ref_latent": file_fingerprint(snap.get("ref_latent")),
        "ref_latents": [file_fingerprint(p) for p in (snap.get("ref_latents") or [])],
        "ref_embed": file_fingerprint(snap.get("ref_embed")),
        "lora_adapter": file_fingerprint(snap.get("lora_adapter")),
    }
