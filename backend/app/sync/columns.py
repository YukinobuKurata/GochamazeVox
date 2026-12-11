"""Columns of the source script (decisions 3-5, 3-8, 3-2f; docs/SYNC_DESIGN.md 1-2).

Only the official Japanese and English names are accepted. Every other column is a pass-through
column: kept as it is, never written.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Kind = Literal["id", "order", "voice", "result"]


@dataclass(frozen=True)
class Column:
    key: str
    ja: str
    en: str
    kind: Kind
    numeric: bool = False
    ja_aliases: tuple[str, ...] = ()
    en_aliases: tuple[str, ...] = ()


COLUMNS: tuple[Column, ...] = (
    Column("id", "ID", "ID", "id"),
    Column("order", "並び順", "Order", "order", numeric=True),
    Column("generate", "生成", "Generate", "voice"),
    Column("speaker", "話者", "Speaker", "voice"),
    Column("voice_caption", "声質", "Voice description", "voice"),
    Column("text", "セリフ", "Line", "voice"),
    Column("reading", "読み上げ", "Reading", "voice"),
    Column(
        "ref_set_name",
        "参照音声グループ",
        "Reference audio group",
        "voice",
        ja_aliases=("参照の組",),
        en_aliases=("Reference set",),
    ),
    Column("style_caption", "演技指示", "Delivery", "voice"),
    Column("speed", "話速", "Speed", "voice", numeric=True),
    Column("seed", "シード", "Seed", "voice", numeric=True),
    Column("result_adopted", "採用ファイル", "Adopted file", "result"),
    Column("result_exported", "書き出しファイル", "Exported file", "result"),
    Column("result_duration", "長さ（秒）", "Duration (sec)", "result", numeric=True),
)
BY_KEY = {c.key: c for c in COLUMNS}
REQUIRED = ("id", "order", "speaker", "text")
# Columns the app may change and write back (decision 3-2e), in sheet order of the sample.
EDITABLE = ("order", "generate", "speaker", "voice_caption", "text", "reading", "ref_set_name",
            "style_caption", "speed", "seed")
RESULTS = ("result_adopted", "result_exported", "result_duration")
GENERATE_SKIP = ("しない", "skip")


@dataclass
class HeaderMap:
    known: dict[str, int]  # key -> column index
    passthrough: list[tuple[int, str]]  # (column index, name)
    duplicates: list[str]
    missing_required: list[str]
    english: bool  # the sheet uses the English names (for columns the app adds)

    def index(self, key: str) -> int | None:
        return self.known.get(key)


def map_header(header: list[str]) -> HeaderMap:
    names: dict[str, tuple[str, bool]] = {}
    for c in COLUMNS:
        names[c.ja] = (c.key, False)
        for alias in c.ja_aliases:
            names[alias] = (c.key, False)
        names[c.en] = (c.key, True)
        for alias in c.en_aliases:
            names[alias] = (c.key, True)
    known: dict[str, int] = {}
    passthrough: list[tuple[int, str]] = []
    duplicates: list[str] = []
    english_votes = japanese_votes = 0
    for index, raw in enumerate(header):
        name = raw.strip()
        hit = names.get(name)
        if hit is None:
            if name:
                passthrough.append((index, name))
            continue
        key, is_english = hit
        if key in known:
            duplicates.append(name)
            continue
        known[key] = index
        if BY_KEY[key].en != BY_KEY[key].ja:
            if is_english:
                english_votes += 1
            else:
                japanese_votes += 1
    english = english_votes > japanese_votes
    missing = [BY_KEY[k].en if english else BY_KEY[k].ja for k in REQUIRED if k not in known]
    return HeaderMap(known, passthrough, duplicates, missing, english)


def display_name(key: str, english: bool) -> str:
    column = BY_KEY[key]
    return column.en if english else column.ja
