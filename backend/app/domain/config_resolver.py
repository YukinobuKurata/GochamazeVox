"""6-tier effective configuration resolver, Caption combiner, validation, and staleness hashing."""
from __future__ import annotations

import hashlib
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.i18n import bi
from app.db.database import dumps_json
from app.domain.lora_compat import (
    ERROR_CODE_LORA_MISMATCH,
    ERROR_CODE_SI_MISMATCH,
    check_lora_model_compat,
    check_speaker_inversion_model_compat,
)
from app.services.dictionary_service import (
    DictionaryApplyResult,
    DictionaryRule,
    apply_dictionary_rules,
)

VALID_SPEAKER_MODES = frozenset({"no_ref", "ref_wav", "ref_wavs", "ref_latent", "ref_latents", "ref_embed"})
VALID_CAPTION_MODES = frozenset(
    {
        "preset_only",
        "preset_plus_dialogue",
        "preset_plus_character_line",
        "override",
        "none",
    }
)
VALID_DURATION_MODES = frozenset({"auto", "speed", "seconds"})


def file_fingerprint(path_str: str | None) -> dict[str, Any] | None:
    """Lightweight fingerprint (path + size + mtime_ns) for detecting external asset edits."""
    if not path_str:
        return None
    p = Path(path_str)
    if not p.exists():
        return {"path": str(p), "exists": False}
    if p.is_dir():
        adapter_cfg = p / "adapter_config.json"
        cfg_stat = adapter_cfg.stat() if adapter_cfg.is_file() else None
        return {
            "path": str(p),
            "exists": True,
            "is_dir": True,
            "adapter_config_exists": cfg_stat is not None,
            "mtime_ns": cfg_stat.st_mtime_ns if cfg_stat else p.stat().st_mtime_ns,
            "size": cfg_stat.st_size if cfg_stat else 0,
        }
    st = p.stat()
    return {
        "path": str(p),
        "exists": True,
        "is_dir": False,
        "size": st.st_size,
        "mtime_ns": st.st_mtime_ns,
    }


def resolve_caption(
    *,
    caption_mode: str,
    preset_caption: str,
    dialogue_common_caption: str | None,
    dc_caption: str | None,
    job_caption: str | None = None,
) -> tuple[str | None, str]:
    """Return (final_caption_or_None, provenance_description)."""
    if job_caption is not None:
        cleaned = job_caption.strip()
        return (cleaned if cleaned else None, "job_override")

    mode = caption_mode if caption_mode in VALID_CAPTION_MODES else "preset_plus_character_line"
    base = (preset_caption or "").strip()
    common = (dialogue_common_caption or "").strip()
    line_char = (dc_caption or "").strip()

    if mode == "none":
        return (None, "explicit_none")
    if mode == "override":
        return (line_char if line_char else None, "dialogue_character_override")
    if mode == "preset_only":
        return (base if base else None, "preset")
    if mode == "preset_plus_dialogue":
        parts = [p for p in (base, common) if p]
        src = "preset+dialogue" if (base and common) else ("dialogue" if common else "preset")
        return (" ".join(parts) if parts else None, src)
    # preset_plus_character_line (default)
    parts = [p for p in (base, common, line_char) if p]
    if not parts:
        return (None, "empty")
    srcs = []
    if base:
        srcs.append("preset")
    if common:
        srcs.append("dialogue")
    if line_char:
        srcs.append("dialogue_character")
    return (" ".join(parts), "+".join(srcs))


@dataclass
class ResolvedGenerationConfig:
    base_model: str
    model_precision: str
    speaker_mode: str
    ref_wav: str | None
    ref_wavs: list[str] | None
    ref_latent: str | None
    ref_latents: list[str] | None
    ref_embed: str | None
    no_ref: bool
    lora_adapter: str | None
    caption: str | None
    duration_mode: str
    speed: float
    duration_scale: float
    seconds: float | None
    seed: int | None
    num_steps: int
    cfg_scale_text: float
    cfg_scale_caption: float
    cfg_scale_speaker: float
    cfg_guidance_mode: str
    t_schedule_mode: str
    sway_coeff: float
    trim_tail: bool
    speaker_uncond_mode: str
    input_text_before_dict: str
    resolved_tts_text: str
    dictionary_result: DictionaryApplyResult
    lora_enabled: bool = True
    lora_adapter_configured: str | None = None
    provenance: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    error_codes: list[str] = field(default_factory=list)
    effective_generation_hash: str = ""

    def to_snapshot_dict(self) -> dict[str, Any]:
        return {
            "base_model": self.base_model,
            "model_precision": self.model_precision,
            "speaker_mode": self.speaker_mode,
            "ref_wav": self.ref_wav,
            "ref_wavs": self.ref_wavs,
            "ref_latent": self.ref_latent,
            "ref_latents": self.ref_latents,
            "ref_embed": self.ref_embed,
            "no_ref": self.no_ref,
            "lora_adapter": self.lora_adapter,
            "lora_enabled": self.lora_enabled,
            "lora_adapter_configured": self.lora_adapter_configured,
            "caption": self.caption,
            "duration_mode": self.duration_mode,
            "speed": self.speed,
            "duration_scale": self.duration_scale,
            "seconds": self.seconds,
            "seed": self.seed,
            "num_steps": self.num_steps,
            "cfg_scale_text": self.cfg_scale_text,
            "cfg_scale_caption": self.cfg_scale_caption,
            "cfg_scale_speaker": self.cfg_scale_speaker,
            "cfg_guidance_mode": self.cfg_guidance_mode,
            "t_schedule_mode": self.t_schedule_mode,
            "sway_coeff": self.sway_coeff,
            "trim_tail": self.trim_tail,
            "speaker_uncond_mode": self.speaker_uncond_mode,
            "input_text_before_dict": self.input_text_before_dict,
            "resolved_tts_text": self.resolved_tts_text,
            "dictionary_result": self.dictionary_result.to_dict(),
            "provenance": dict(self.provenance),
            "warnings": list(self.warnings),
            "effective_generation_hash": self.effective_generation_hash,
            "asset_fingerprints": {
                "ref_wav": file_fingerprint(self.ref_wav),
                "ref_wavs": [file_fingerprint(p) for p in (self.ref_wavs or [])],
                "ref_latent": file_fingerprint(self.ref_latent),
                "ref_latents": [file_fingerprint(p) for p in (self.ref_latents or [])],
                "ref_embed": file_fingerprint(self.ref_embed),
                "lora_adapter": file_fingerprint(self.lora_adapter),
            },
        }


def count_spoken_characters(text: str) -> int:
    """Count approximate spoken characters (excluding whitespace, punctuation, and symbols/emojis)."""
    count = 0
    for ch in text or "":
        if ch.isspace():
            continue
        cat = unicodedata.category(ch)
        if cat and cat[0] in {"L", "N"}:
            count += 1
    return count


def _pick_first_not_none(*pairs: tuple[Any, str]) -> tuple[Any, str]:
    for val, src in pairs:
        if val is not None:
            return val, src
    return None, "default"


def resolve_effective_config(
    *,
    app_settings: dict[str, Any],
    project_defaults: dict[str, Any],
    preset: dict[str, Any] | None,
    dialogue: dict[str, Any],
    dialogue_character: dict[str, Any],
    dictionary_rules: list[DictionaryRule],
    excluded_entry_ids: set[str] | None = None,
    job_overrides: dict[str, Any] | None = None,
) -> ResolvedGenerationConfig:
    """Resolve all 6 inheritance tiers and validate mutual exclusion & asset existence."""
    job = job_overrides or {}
    preset = preset or {}
    preset_inf = preset.get("inference_params") or {}
    dc_inf = dialogue_character.get("inference_params") or {}
    proj_inf = project_defaults.get("inference_params") or {}
    job_inf = job.get("inference_params") or {}
    provenance: dict[str, str] = {}
    warnings: list[str] = []
    errors: list[str] = []
    error_codes: list[str] = []

    # 1. Text selection before dictionary (4-layer text separation)
    dc_manual_tts = dialogue_character.get("tts_text")
    dlg_manual_tts = dialogue.get("tts_text")
    is_manual_tts = False
    if job.get("tts_text"):
        raw_tts_text = str(job["tts_text"])
        provenance["tts_text"] = "job_override"
        is_manual_tts = True
    elif dc_manual_tts is not None and str(dc_manual_tts).strip() != "":
        raw_tts_text = str(dc_manual_tts)
        provenance["tts_text"] = "dialogue_character"
        is_manual_tts = True
    elif dlg_manual_tts is not None and str(dlg_manual_tts).strip() != "":
        raw_tts_text = str(dlg_manual_tts)
        provenance["tts_text"] = "dialogue"
        is_manual_tts = True
    else:
        raw_tts_text = str(dialogue.get("text") or "")
        provenance["tts_text"] = "dialogue.text"

    dict_enabled_dc = bool(dialogue_character.get("dictionary_enabled", True))
    apply_to_manual = bool(dialogue_character.get("apply_dictionary_to_manual_tts", True))
    should_apply_dict = dict_enabled_dc and (not is_manual_tts or apply_to_manual)
    if "dictionary_enabled" in job:
        should_apply_dict = bool(job["dictionary_enabled"])

    dict_res = apply_dictionary_rules(
        raw_tts_text,
        dictionary_rules,
        excluded_entry_ids=excluded_entry_ids,
        enabled=should_apply_dict,
    )
    if dict_res.conflicts:
        warnings.append(
            bi(
                f"辞書に同一優先度の読み競合が {len(dict_res.conflicts)} 件あります。",
                f"{len(dict_res.conflicts)} same-priority dictionary reading conflict(s) detected.",
            )
        )
    if not dict_res.resolved_text.strip():
        errors.append(bi("読み上げ用テキストが空です。", "TTS reading text is empty."))

    # 2. Model & precision
    base_model, provenance["base_model"] = _pick_first_not_none(
        (job.get("base_model"), "job_override"),
        (preset.get("base_model"), "preset"),
        (project_defaults.get("base_model"), "project"),
        (app_settings.get("default_base_model", "Aratako/Irodori-TTS-v4.1-Small"), "app"),
    )
    model_precision, provenance["model_precision"] = _pick_first_not_none(
        (job.get("model_precision"), "job_override"),
        (preset.get("model_precision"), "preset"),
        (project_defaults.get("model_precision"), "project"),
        (app_settings.get("default_model_precision", "fp32"), "app"),
    )

    # 3. Speaker mode (strict mutual exclusion)
    speaker_mode = str(job.get("speaker_mode") or preset.get("speaker_mode") or "no_ref")
    if speaker_mode not in VALID_SPEAKER_MODES:
        errors.append(
            bi(
                f"未対応の話者指定方式です: {speaker_mode}",
                f"Unsupported speaker mode: {speaker_mode}",
            )
        )
        speaker_mode = "no_ref"
    provenance["speaker_mode"] = "job_override" if job.get("speaker_mode") else "preset"

    ref_wav = ref_latent = ref_embed = None
    ref_wavs: list[str] | None = None
    ref_latents: list[str] | None = None
    no_ref = False

    preset_ref_wavs = list(job.get("ref_audio_paths") or preset.get("ref_audio_paths") or [])
    preset_ref_latents = list(job.get("ref_latent_paths") or preset.get("ref_latent_paths") or [])
    preset_si = job.get("speaker_inversion_path") if "speaker_inversion_path" in job else preset.get("speaker_inversion_path")

    if speaker_mode == "no_ref":
        no_ref = True
    elif speaker_mode == "ref_wav":
        if not preset_ref_wavs:
            errors.append(
                bi(
                    "話者指定方式が「参照音声」ですが、参照音声ファイルが指定されていません。",
                    'Speaker mode is "Reference Audio", but no reference audio file is configured.',
                )
            )
        else:
            ref_wav = preset_ref_wavs[0]
            if not Path(ref_wav).is_file():
                errors.append(
                    bi(
                        f"参照音声ファイルが見つかりません: {ref_wav}",
                        f"Reference audio file not found: {ref_wav}",
                    )
                )
    elif speaker_mode == "ref_wavs":
        if not preset_ref_wavs:
            errors.append(
                bi(
                    "話者指定方式が「複数参照音声」ですが、ファイルが指定されていません。",
                    'Speaker mode is "Multiple Reference Audio", but no files are configured.',
                )
            )
        else:
            ref_wavs = preset_ref_wavs
            for p in ref_wavs:
                if not Path(p).is_file():
                    errors.append(
                        bi(
                            f"参照音声ファイルが見つかりません: {p}",
                            f"Reference audio file not found: {p}",
                        )
                    )
    elif speaker_mode == "ref_latent":
        if not preset_ref_latents:
            errors.append(
                bi(
                    "話者指定方式が「Reference Latent」ですが、ファイルが指定されていません。",
                    'Speaker mode is "Reference Latent", but no file is configured.',
                )
            )
        else:
            ref_latent = preset_ref_latents[0]
            if not Path(ref_latent).is_file():
                errors.append(
                    bi(
                        f"Reference Latent ファイルが見つかりません: {ref_latent}",
                        f"Reference Latent file not found: {ref_latent}",
                    )
                )
    elif speaker_mode == "ref_latents":
        if not preset_ref_latents:
            errors.append(
                bi(
                    "話者指定方式が「複数 Reference Latent」ですが、ファイルが指定されていません。",
                    'Speaker mode is "Multiple Reference Latents", but no files are configured.',
                )
            )
        else:
            ref_latents = preset_ref_latents
            for p in ref_latents:
                if not Path(p).is_file():
                    errors.append(
                        bi(
                            f"Reference Latent ファイルが見つかりません: {p}",
                            f"Reference Latent file not found: {p}",
                        )
                    )
    elif speaker_mode == "ref_embed":
        if not preset_si:
            errors.append(
                bi(
                    "話者指定方式が「Speaker Inversion」ですが、.speaker.safetensors が指定されていません。",
                    'Speaker mode is "Speaker Inversion", but no .speaker.safetensors file is configured.',
                )
            )
        else:
            ref_embed = str(preset_si)
            if not Path(ref_embed).is_file():
                errors.append(
                    bi(
                        f"Speaker Inversion ファイルが見つかりません: {ref_embed}",
                        f"Speaker Inversion file not found: {ref_embed}",
                    )
                )
            elif not ref_embed.lower().endswith(".speaker.safetensors"):
                warnings.append(
                    bi(
                        "Speaker Inversion ファイルの拡張子が .speaker.safetensors ではありません。",
                        "Speaker Inversion file does not have the .speaker.safetensors extension.",
                    )
                )
            else:
                si_compat = check_speaker_inversion_model_compat(
                    base_model=str(base_model), si_path=ref_embed
                )
                if si_compat.error:
                    errors.append(si_compat.error)
                    error_codes.append(ERROR_CODE_SI_MISMATCH)

    # 4. LoRA adapter (independent of speaker_mode; PEFT directory)
    lora_raw = job.get("lora_adapter_path") if "lora_adapter_path" in job else preset.get("lora_adapter_path")
    lora_configured = str(lora_raw).strip() if lora_raw else None

    if "lora_enabled" in job:
        lora_enabled = bool(job["lora_enabled"])
        provenance["lora_adapter"] = "job_override"
    elif "lora_enabled" in preset:
        lora_enabled = bool(preset["lora_enabled"])
        provenance["lora_adapter"] = "preset" if lora_enabled else "disabled"
    else:
        lora_enabled = bool(lora_configured)
        provenance["lora_adapter"] = "preset" if lora_enabled else "disabled"

    lora_adapter: str | None = None
    if not lora_enabled:
        lora_adapter = None
        if "lora_enabled" not in job:
            provenance["lora_adapter"] = "disabled"
    else:
        lora_adapter = lora_configured
        if lora_adapter:
            lora_dir = Path(lora_adapter)
            if not lora_dir.is_dir():
                errors.append(
                    bi(
                        f"LoRA アダプターディレクトリが見つかりません: {lora_adapter}",
                        f"LoRA adapter directory not found: {lora_adapter}",
                    )
                )
            elif not (lora_dir / "adapter_config.json").is_file():
                errors.append(
                    bi(
                        f"LoRA ディレクトリ内に adapter_config.json が見つかりません: {lora_adapter}",
                        f"adapter_config.json not found in LoRA directory: {lora_adapter}",
                    )
                )
            else:
                compat = check_lora_model_compat(base_model=str(base_model), lora_path=lora_adapter)
                if compat.error:
                    errors.append(compat.error)
                    error_codes.append(ERROR_CODE_LORA_MISMATCH)
                if compat.warning:
                    warnings.append(compat.warning)

    # 5. Caption
    caption_mode = str(
        job.get("caption_mode")
        or dialogue_character.get("caption_mode")
        or "preset_plus_character_line"
    )
    caption, provenance["caption"] = resolve_caption(
        caption_mode=caption_mode,
        preset_caption=str(preset.get("base_caption") or ""),
        dialogue_common_caption=dialogue.get("common_caption"),
        dc_caption=dialogue_character.get("caption"),
        job_caption=job.get("caption"),
    )

    # 6. Duration mode & speed / seconds (exclusive, never double-applied)
    duration_mode, provenance["duration_mode"] = _pick_first_not_none(
        (job.get("duration_mode"), "job_override"),
        (dialogue_character.get("duration_mode"), "dialogue_character"),
        (preset.get("duration_mode"), "preset"),
        (project_defaults.get("duration_mode"), "project"),
        ("auto", "app"),
    )
    if duration_mode not in VALID_DURATION_MODES:
        duration_mode = "auto"

    speed_val, provenance["speed"] = _pick_first_not_none(
        (job.get("speed"), "job_override"),
        (dialogue_character.get("speed"), "dialogue_character"),
        (dialogue.get("common_speed"), "dialogue"),
        (preset.get("default_speed"), "preset"),
        (project_defaults.get("default_speed"), "project"),
        (app_settings.get("default_speed", 1.0), "app"),
    )
    speed = float(speed_val)
    if speed <= 0:
        errors.append(
            bi(
                "話速倍率は 0 より大きい数値で指定してください。",
                "Speaking speed multiplier must be greater than 0.",
            )
        )
        speed = 1.0
    elif speed < 0.5 or speed > 2.0:
        warnings.append(
            bi(
                f"話速倍率 {speed:.2f}x は極端な値のため、読み飛ばしや途切れが発生する可能性があります。",
                f"Speaking speed {speed:.2f}x is extreme and may cause skipped words or audio cutoffs.",
            )
        )

    target_sec_val, provenance["target_seconds"] = _pick_first_not_none(
        (job.get("target_seconds"), "job_override"),
        (dialogue_character.get("target_seconds"), "dialogue_character"),
        (preset.get("target_seconds"), "preset"),
    )

    # If user explicitly set speed != 1.0 while duration_mode was 'auto', treat as speed scaling
    effective_duration_mode = duration_mode
    if effective_duration_mode == "auto" and abs(speed - 1.0) > 1e-6:
        effective_duration_mode = "speed"

    seconds: float | None = None
    duration_scale = 1.0
    if effective_duration_mode == "seconds":
        if target_sec_val is None or float(target_sec_val) <= 0:
            errors.append(
                bi(
                    "目標音声長モードですが、有効な秒数が指定されていません。",
                    "Target Duration mode is active, but no valid duration in seconds is set.",
                )
            )
        else:
            seconds = float(target_sec_val)
            if seconds < 0.5 or seconds > 25.0:
                warnings.append(
                    bi(
                        f"目標音声長 {seconds:.2f}秒 は極端な値のため、読み飛ばし・途中切れ・繰り返しが発生する可能性があります。",
                        f"Target duration {seconds:.2f}s is extreme and may cause skipped words, truncation, or repetition.",
                    )
                )
            else:
                spoken_chars = count_spoken_characters(dict_res.resolved_text)
                if spoken_chars >= 1:
                    chars_per_sec = spoken_chars / seconds
                    if chars_per_sec > 14.0:
                        warnings.append(
                            bi(
                                f"目標音声長 {seconds:.2f}秒 はテキスト量（約{spoken_chars}文字 / {chars_per_sec:.1f}文字/秒）に対して極端に短いため、読み飛ばしや途中切れが発生する可能性があります。",
                                f"Target duration {seconds:.2f}s is very short for the text (~{spoken_chars} chars / {chars_per_sec:.1f} chars/s) and may cause skipped words or cutoffs.",
                            )
                        )
                    elif spoken_chars >= 3 and chars_per_sec < 1.8:
                        warnings.append(
                            bi(
                                f"目標音声長 {seconds:.2f}秒 はテキスト量（約{spoken_chars}文字 / {chars_per_sec:.1f}文字/秒）に対して長すぎるため、発話の繰り返しや余計な発話・長い無音が発生する可能性があります。",
                                f"Target duration {seconds:.2f}s is very long for the text (~{spoken_chars} chars / {chars_per_sec:.1f} chars/s) and may cause repeated words, extra speech, or long silence.",
                            )
                        )
    elif effective_duration_mode == "speed":
        duration_scale = round(1.0 / speed, 6)

    # 7. Seed
    if "seed" in job:
        seed = job["seed"]
        provenance["seed"] = "job_override"
    elif dialogue_character.get("seed") is not None:
        seed = int(dialogue_character["seed"])
        provenance["seed"] = "dialogue_character"
    elif preset.get("seed_mode") == "fixed" and preset.get("fixed_seed") is not None:
        seed = int(preset["fixed_seed"])
        provenance["seed"] = "preset"
    else:
        seed = None
        provenance["seed"] = "random"

    # 8. Advanced inference parameters
    def _inf(name: str, default: Any) -> Any:
        val, src = _pick_first_not_none(
            (job_inf.get(name), "job_override"),
            (dc_inf.get(name), "dialogue_character"),
            (preset_inf.get(name), "preset"),
            (proj_inf.get(name), "project"),
            (app_settings.get(f"default_{name}", default), "app"),
        )
        provenance[name] = src
        return val

    num_steps = int(_inf("num_steps", 40))
    cfg_scale_text = float(_inf("cfg_scale_text", 3.0))
    cfg_scale_caption = float(_inf("cfg_scale_caption", 3.0))
    cfg_scale_speaker = float(_inf("cfg_scale_speaker", 5.0))
    cfg_guidance_mode = str(_inf("cfg_guidance_mode", "independent"))
    t_schedule_mode = str(_inf("t_schedule_mode", "linear"))
    sway_coeff = float(_inf("sway_coeff", -1.0))
    trim_tail = bool(_inf("trim_tail", True))
    speaker_uncond_mode = str(_inf("speaker_uncond_mode", "mask"))

    if num_steps < 1 or num_steps > 200:
        errors.append(
            bi(
                f"num_steps は 1〜200 の範囲で指定してください（現在: {num_steps}）。",
                f"num_steps must be between 1 and 200 (got {num_steps}).",
            )
        )

    # 9. Compute normalized effective generation hash (for staleness detection)
    hash_payload = {
        "base_model": base_model,
        "model_precision": model_precision,
        "speaker_mode": speaker_mode,
        "ref_wav": file_fingerprint(ref_wav),
        "ref_wavs": [file_fingerprint(p) for p in (ref_wavs or [])],
        "ref_latent": file_fingerprint(ref_latent),
        "ref_latents": [file_fingerprint(p) for p in (ref_latents or [])],
        "ref_embed": file_fingerprint(ref_embed),
        "lora_adapter": file_fingerprint(lora_adapter),
        "caption": caption,
        "resolved_tts_text": dict_res.resolved_text,
        "duration_mode": effective_duration_mode,
        "duration_scale": duration_scale,
        "seconds": seconds,
        "num_steps": num_steps,
        "cfg_scale_text": cfg_scale_text,
        "cfg_scale_caption": cfg_scale_caption,
        "cfg_scale_speaker": cfg_scale_speaker,
        "cfg_guidance_mode": cfg_guidance_mode,
        "t_schedule_mode": t_schedule_mode,
        "sway_coeff": sway_coeff,
        "trim_tail": trim_tail,
        "speaker_uncond_mode": speaker_uncond_mode,
    }
    gen_hash = hashlib.sha256(dumps_json(hash_payload).encode("utf-8")).hexdigest()

    return ResolvedGenerationConfig(
        base_model=str(base_model),
        model_precision=str(model_precision),
        speaker_mode=speaker_mode,
        ref_wav=ref_wav,
        ref_wavs=ref_wavs,
        ref_latent=ref_latent,
        ref_latents=ref_latents,
        ref_embed=ref_embed,
        no_ref=no_ref,
        lora_adapter=lora_adapter,
        lora_enabled=bool(lora_enabled),
        lora_adapter_configured=lora_configured,
        caption=caption,
        duration_mode=effective_duration_mode,
        speed=speed,
        duration_scale=duration_scale,
        seconds=seconds,
        seed=seed,
        num_steps=num_steps,
        cfg_scale_text=cfg_scale_text,
        cfg_scale_caption=cfg_scale_caption,
        cfg_scale_speaker=cfg_scale_speaker,
        cfg_guidance_mode=cfg_guidance_mode,
        t_schedule_mode=t_schedule_mode,
        sway_coeff=sway_coeff,
        trim_tail=trim_tail,
        speaker_uncond_mode=speaker_uncond_mode,
        input_text_before_dict=raw_tts_text,
        resolved_tts_text=dict_res.resolved_text,
        dictionary_result=dict_res,
        provenance=provenance,
        warnings=warnings,
        errors=errors,
        error_codes=error_codes,
        effective_generation_hash=gen_hash,
    )
