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


def render(template: str, ctx: NameContext, *, text_chars: int | None = None) -> str:
    """The file name for the template. ``text_chars`` overrides every {text} length (to fit a path)."""
    if not template.lower().endswith(".wav"):
        template += ".wav"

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

    stem = _TOKEN.sub(value, template[:-4])
    stem = sanitize(stem)
    return stem[: MAX_NAME_LENGTH - 8] + ".wav"


def fit_to_folder(template: str, ctx: NameContext, folder_length: int, max_path: int) -> str:
    """Shorten {text} until folder + name fits (3-2k (3))."""
    name = render(template, ctx)
    chars = MAX_TEXT_CHARS
    while folder_length + 1 + len(name) > max_path and chars > 0:
        chars = min(chars, len(clean_text(ctx.text))) - 1
        name = render(template, ctx, text_chars=max(chars, 0))
    return name


def with_suffix(name: str, n: int) -> str:
    """name.wav -> name_2.wav (3-2k (1): never overwrite)."""
    return f"{name[:-4]}_{n}.wav"
