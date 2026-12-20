"""Fingerprint of what is sent to v5 (docs/ARCHITECTURE.md chapter 5, decision chapter 9)."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from app.domain.voice import VoicePlan

PART_NAMES = ("text", "style", "voice", "lora", "speed", "cfg", "model")


def _digest(value: Any) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def fingerprint_parts(
    text: str, plan: VoicePlan, *, model: dict[str, Any], source_text: str | None = None,
) -> dict[str, str]:
    voice = {
        "mode": plan.mode,
        "caption": plan.voice_caption or "",
        "refs": list(plan.ref_sha256),
        "si": plan.si_sha256 or "",
    }
    parts = {
        "text": _digest(text),
        "style": _digest(plan.style_caption or ""),
        "voice": _digest(voice),
        "lora": _digest(plan.lora_sha256 or "none"),
        "speed": _digest(round(plan.speed, 6)),
        "cfg": _digest({k: round(v, 6) for k, v in sorted(plan.cfg.items())}),
        "model": _digest(model),
    }
    if source_text is not None and source_text != text:
        parts["source_text"] = _digest(source_text)
    return parts


def combine(parts: dict[str, str]) -> str:
    return hashlib.sha256("|".join(parts[name] for name in PART_NAMES).encode()).hexdigest()


def changed_parts(old: dict[str, str], new: dict[str, str]) -> list[str]:
    """The reasons for a needs-regeneration mark, in a fixed order."""
    changed = [name for name in PART_NAMES if old.get(name) != new.get(name)]
    if "text" in changed and old.get("source_text", old.get("text")) == new.get("source_text", new.get("text")):
        changed[0] = "dictionary"
    return changed


def variant_source(line: dict) -> dict[str, str]:
    # Raw script differences can be hidden by a fixed reading or dictionary.
    return {k: _digest(line[k]) for k in ("text", "reading", "speaker")}


def variant_ack(line: dict, parts: dict, take_id: str) -> str:
    """A manual acknowledgement covers just this take and the current source."""
    if line["adopted_take_id"]:
        return _digest(["variant-v1", take_id, variant_source(line), parts])
    return _digest(["latest-variant-v1", take_id, variant_source(line), parts])


def variant_changes(old: dict, parts: dict, line: dict, metadata: dict) -> list[str]:
    reasons = changed_parts(old, parts)
    for key in ("speed", "style"):
        if key in reasons and parts[key] == metadata["original"].get(key):
            reasons.remove(key)
    for key, value in variant_source(line).items():
        if metadata["source"].get(key) != value:
            reason = {"text": "original", "reading": "reading", "speaker": "voice"}[key]
            if reason not in reasons:
                reasons.append(reason)
    return reasons
