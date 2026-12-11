"""Frame-based timing and SRT formatting for audio exports."""
from __future__ import annotations

import re
from collections.abc import Iterable
from fractions import Fraction

_TAG = re.compile(r"\[[^\[\]\r\n]*\]|<[^<>\r\n]*>")
_RUBY = re.compile(r"[|｜]([^《\r\n]+)《[^》\r\n]*》")


def round_half_up(value: Fraction) -> int:
    """Round a non-negative frame or time value, with exact half ties rounded up."""
    return int(value + Fraction(1, 2))


def timeline(frame_counts: Iterable[int], gap_frames: int) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    start = 0
    for count in frame_counts:
        end = start + count
        spans.append((start, end))
        start = end + gap_frames
    return spans


def caption_text(text: str, speaker: str = "") -> str:
    text = _TAG.sub("", _RUBY.sub(r"\1", text))
    if not text.strip():
        return ""
    return f"{speaker}：{text}" if speaker.strip() else text


def _timestamp(frames: int, rate: int) -> str:
    whole, milliseconds = divmod(round_half_up(Fraction(frames * 1000, rate)), 1000)
    minutes, seconds = divmod(whole, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{milliseconds:03d}"


def render_srt(cues: Iterable[tuple[int, int, str]], rate: int) -> bytes:
    blocks = []
    previous_end = 0
    for start, end, text in cues:
        if not text.strip():
            continue
        start = max(start, previous_end)
        end = max(start, end)
        body = text.replace("\r\n", "\n").replace("\r", "\n")
        blocks.append(f"{len(blocks) + 1}\n{_timestamp(start, rate)} --> {_timestamp(end, rate)}\n{body}\n\n")
        previous_end = end
    return "".join(blocks).replace("\n", "\r\n").encode("utf-8")
