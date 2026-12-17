"""How one line's voice, acting and strengths are decided (decisions chapter 6, 18-3, 23).

The result names everything the worker needs, as absolute paths, plus what the fingerprint
needs (file hashes). It never guesses: when a line cannot be generated as asked, ``error`` is
set and nothing is sent to v5.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Official v5 defaults (decision 23-2): text, speaker, voice, style, tag.
DEFAULT_CFG: dict[str, float] = {"text": 3.0, "speaker": 5.0, "voice": 3.0, "style": 5.0, "tag": 5.0}
CFG_KEYS = tuple(DEFAULT_CFG)

# Model kinds (decision 18-8, 24-1). LoRA and Speaker Inversion: normal model only (6-8).
MODEL_KINDS = ("normal", "int8", "pdd4")


@dataclass(frozen=True)
class RefClip:
    path: Path
    sha256: str


@dataclass(frozen=True)
class RefSet:
    name: str
    is_default: bool
    clips: tuple[RefClip, ...]


@dataclass(frozen=True)
class CharacterVoice:
    slug: str
    display_name: str
    voice_mode: str  # reference / speaker_inversion / voice_caption / none
    voice_caption: str = ""
    default_style_caption: str = ""
    default_speed: float | None = None
    cfg: dict[str, float] = field(default_factory=dict)
    ref_sets: tuple[RefSet, ...] = ()
    si_path: Path | None = None
    si_sha256: str | None = None
    lora_path: Path | None = None
    lora_sha256: str | None = None


@dataclass(frozen=True)
class LineInput:
    speaker: str
    voice_caption: str
    ref_set_name: str
    style_caption: str
    speed: float | None
    cfg_override: dict[str, float]


@dataclass
class VoicePlan:
    mode: str
    character_slug: str | None = None
    voice_caption: str | None = None
    ref_paths: list[Path] = field(default_factory=list)
    ref_sha256: list[str] = field(default_factory=list)
    ref_set_name: str | None = None
    si_path: Path | None = None
    si_sha256: str | None = None
    lora_path: Path | None = None
    lora_sha256: str | None = None
    style_caption: str | None = None
    speed: float = 1.0
    cfg: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_CFG))
    warnings: list[str] = field(default_factory=list)
    error: str | None = None
    error_params: dict[str, Any] = field(default_factory=dict)


def _clean(text: str | None) -> str:
    return (text or "").strip()


def resolve_voice(
    line: LineInput,
    character: CharacterVoice | None,
    *,
    model_kind: str,
    use_lora: bool = True,
) -> VoicePlan:
    plan = VoicePlan(mode="none")
    style = _clean(line.style_caption) or (_clean(character.default_style_caption) if character else "")
    plan.style_caption = style or None
    speed = line.speed if line.speed is not None else (character.default_speed if character else None)
    plan.speed = float(speed) if speed else 1.0
    cfg = dict(DEFAULT_CFG)
    if character:
        cfg.update({k: float(v) for k, v in character.cfg.items() if k in DEFAULT_CFG})
    cfg.update({k: float(v) for k, v in line.cfg_override.items() if k in DEFAULT_CFG})
    plan.cfg = {} if model_kind == "pdd4" else cfg

    column_caption = _clean(line.voice_caption)
    if character is None:
        # 6-3 (2)(3): the line's voice description column, else no voice at all.
        if column_caption:
            plan.mode = "voice_caption"
            plan.voice_caption = column_caption
            plan.warnings.append("voice_varies_per_line")  # 6-11
        else:
            plan.warnings.append("no_voice")
        if _clean(line.ref_set_name):
            plan.error = "ref_set_not_found"
            plan.error_params = {"name": _clean(line.ref_set_name)}
        return plan

    plan.character_slug = character.slug
    mode = character.voice_mode
    plan.mode = mode
    if column_caption and mode != "none":
        plan.warnings.append("voice_caption_column_ignored")  # 6-4
    if mode == "reference":
        wanted = _clean(line.ref_set_name)
        chosen = None
        for ref_set in character.ref_sets:
            if (wanted and ref_set.name == wanted) or (not wanted and ref_set.is_default):
                chosen = ref_set
                break
        if chosen is None:
            plan.error = "ref_set_not_found"  # 6-15: never generate with another voice
            plan.error_params = {"name": wanted, "character": character.display_name}
            return plan
        if not chosen.clips:
            plan.error = "ref_set_empty"
            plan.error_params = {"name": chosen.name, "character": character.display_name}
            return plan
        plan.ref_set_name = chosen.name
        plan.ref_paths = [clip.path for clip in chosen.clips]
        plan.ref_sha256 = [clip.sha256 for clip in chosen.clips]
    elif mode == "speaker_inversion":
        if character.si_path is None:
            plan.error = "speaker_inversion_missing"
            return plan
        if model_kind != "normal":
            plan.error = "speaker_inversion_needs_normal_model"  # 6-8
            return plan
        plan.si_path = character.si_path
        plan.si_sha256 = character.si_sha256
    elif mode == "voice_caption":
        caption = _clean(character.voice_caption)
        if caption:
            plan.voice_caption = caption
            plan.warnings.append("voice_varies_per_line")
        else:
            plan.mode = "none"
            plan.warnings.append("no_voice")
    else:
        # The character exists but has no voice: fall back to the column, like 6-3 (2).
        if column_caption:
            plan.mode = "voice_caption"
            plan.voice_caption = column_caption
            plan.warnings.append("voice_varies_per_line")
        else:
            plan.warnings.append("no_voice")

    if character.lora_path is not None and (use_lora or model_kind == "pdd4"):
        if model_kind == "normal":
            plan.lora_path = character.lora_path
            plan.lora_sha256 = character.lora_sha256
        elif model_kind == "pdd4":
            plan.error = "pdd4_lora"
        else:
            plan.warnings.append("lora_skipped_model")  # 6-8
    if _clean(line.ref_set_name) and mode != "reference":
        plan.warnings.append("ref_set_ignored")
    return plan


def sampling_fields(plan: VoicePlan, text: str) -> dict[str, Any]:
    """The SamplingRequest fields for one line (docs/ARCHITECTURE.md 3-3). Only real v5 fields."""
    fields: dict[str, Any] = {
        "text": text,
        "style_caption": plan.style_caption,
        "duration_scale": 1.0 / plan.speed,  # D-5: speed is a rate, v5 wants a length scale
    }
    if plan.cfg:
        fields["cfg_guidance_mode"] = "independent"
        fields.update({f"cfg_scale_{key}": value for key, value in plan.cfg.items()})
    else:
        fields["num_steps"] = 4
    if plan.voice_caption:
        fields["voice_caption"] = plan.voice_caption
    if len(plan.ref_paths) == 1:
        fields["ref_wav"] = str(plan.ref_paths[0])
    elif plan.ref_paths:
        fields["ref_wavs"] = [str(p) for p in plan.ref_paths]
    if plan.si_path is not None:
        fields["ref_embed"] = str(plan.si_path)
    if plan.lora_path is not None:
        fields["lora_adapter"] = str(plan.lora_path)
    return fields
