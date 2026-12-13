"""Take file names from a template (decisions 3-2i, 3-2k)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from app.core.security import MAX_NAME_LENGTH

DEFAULT_TAKE_TEMPLATE = "{YYMMDD}_{project_id}_{order}_{take}_{character}{Speaker Inversion}{LoRA}_{text}.wav"
PLACEHOLDERS = (
    "{YYMMDD}", "{order}", "{order_num}", "{line_id}", "{character}", "{take}", "{scene_id}",
    "{cut_id}", "{project_id}", "{project}", "{Speaker Inversion}", "{LoRA}", "{text}", "{text:N}",
)
DEFAULT_TEXT_CHARS = 30
MAX_TEXT_CHARS = 60
UNASSIGNED_CHARACTER = "unassigned"

_TOKEN = re.compile(r"\{(YYMMDD|order|order_num|line_id|character|take|scene_id|cut_id|project_id|project|Speaker Inversion|LoRA|text(?::(\d+))?)\}")
_FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RUBY = re.compile(r"[|｜]([^《]+)《[^》]*》")


@dataclass(frozen=True)
class NameContext:
    created: datetime
    project_code: str
    project_name: str
    order_position: int
    line_id: str
    character: str | None
    take_no: int
    scene_id: str
    cut_id: str
    used_speaker_inversion: bool
    used_lora: bool
    text: str


def clean_text(text: str) -> str:
    text = _RUBY.sub(r"\1", text)
    text = re.sub(r"[\[<][^\]>]*[\]>]", "", text)  # tags
    text = re.sub(r"\s+", " ", text).strip()
    return _FORBIDDEN.sub("_", text)


def sanitize(name: str) -> str:
    name = _FORBIDDEN.sub("_", name)
    name = re.sub(r"\s+", " ", name).strip().rstrip(". ")
    return name or "take"


def _normalize_ext(ext: str) -> str:
    clean = ext.lower() if ext.startswith(".") else f".{ext.lower()}"
    if clean not in (".wav", ".mp3"):
        raise ValueError(f"unsupported audio extension: {ext!r}")
    return clean


def render(template: str, ctx: NameContext, *, text_chars: int | None = None, ext: str = ".wav") -> str:
    """The file name for the template. ``text_chars`` overrides every {text} length (to fit a path)."""
    suffix = _normalize_ext(ext)
    raw_stem = template[:-4] if template.lower().endswith((".wav", ".mp3")) else template

    def value(match: re.Match[str]) -> str:
        key, width = match.group(1), match.group(2)
        if key.startswith("text"):
            limit = text_chars if text_chars is not None else int(width or DEFAULT_TEXT_CHARS)
            return clean_text(ctx.text)[: min(limit, MAX_TEXT_CHARS)]
        return {
            "YYMMDD": ctx.created.strftime("%y%m%d"),
            "order": f"{ctx.order_position:04d}",
            "order_num": str(ctx.order_position),
            "line_id": ctx.line_id,
            "character": ctx.character or UNASSIGNED_CHARACTER,
            "take": f"take{ctx.take_no:03d}",
            "scene_id": ctx.scene_id or "scene",
            "cut_id": ctx.cut_id or "cut",
            "project_id": ctx.project_code,
            "project": ctx.project_name,
            "Speaker Inversion": "_SI" if ctx.used_speaker_inversion else "",
            "LoRA": "_LoRA" if ctx.used_lora else "",
        }[key]

    stem = _TOKEN.sub(value, raw_stem)
    stem = sanitize(stem)
    return stem[: MAX_NAME_LENGTH - 8] + suffix


def fit_to_folder(
    template: str, ctx: NameContext, folder_length: int, max_path: int, *, ext: str = ".wav",
) -> str:
    """Shorten {text} until folder + name fits (3-2k (3))."""
    name = render(template, ctx, ext=ext)
    chars = MAX_TEXT_CHARS
    while folder_length + 1 + len(name) > max_path and chars > 0:
        chars = min(chars, len(clean_text(ctx.text))) - 1
        name = render(template, ctx, text_chars=max(chars, 0), ext=ext)
    return name


def with_suffix(name: str, n: int) -> str:
    """name.wav -> name_2.wav, name.mp3 -> name_2.mp3 (3-2k (1): never overwrite)."""
    if name.lower().endswith((".wav", ".mp3")):
        return f"{name[:-4]}_{n}{name[-4:]}"
    dot = name.rfind(".")
    if dot > 0:
        return f"{name[:dot]}_{n}{name[dot:]}"
    return f"{name}_{n}"
