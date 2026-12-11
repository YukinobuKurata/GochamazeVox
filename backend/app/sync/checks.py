"""Reading rows of the source script and checking them (docs/SYNC_DESIGN.md 3-1 steps 2-3).

Checks never stop an import; they are listed on the confirmation screen (screen C).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.services.repo import match_key
from app.sources.table import SheetTable
from app.sync.columns import BY_KEY, EDITABLE, GENERATE_SKIP, RESULTS, HeaderMap
from app.sync.values import clean_text

RANGE_TAGS = ("whisper", "emphasis", "soft", "fast", "slow", "stress", "forceful")  # decision 18-4
_ANGLE = re.compile(r"<(/?)([^<>]*)>")
_SQUARE = re.compile(r"\[([^\[\]]*)\]")
_JAPANESE = re.compile(r"[぀-ヿ㐀-鿿ｦ-ﾟ]")


@dataclass
class SourceLine:
    row_number: int
    id_text: str
    key: str  # match key with the id prefix
    values: dict[str, str]  # column key -> text, for the known columns present in the sheet
    formulas: set[str]  # column keys whose cell holds a formula
    passthrough: list[list[str]]  # [[column name, value], ...] in sheet order


@dataclass
class Issue:
    code: str
    row_number: int | None = None
    line_id_text: str | None = None
    params: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "row": self.row_number, "id": self.line_id_text, "params": self.params}


@dataclass
class ParsedSource:
    lines: list[SourceLine]
    issues: list[Issue]
    next_id: int
    row_order: list[tuple[int, str | None]]  # every data row: (row number, key or None)


def parse(table: SheetTable, header: HeaderMap, id_prefix: str) -> ParsedSource:
    issues: list[Issue] = []
    lines: list[SourceLine] = []
    seen: dict[str, int] = {}
    row_order: list[tuple[int, str | None]] = []
    numeric_ids: list[int] = []
    id_index = header.index("id")
    for row in table.rows:
        if row.is_empty():
            row_order.append((row.row_number, None))
            continue
        id_cell = row.get(id_index)
        id_text = clean_text(id_cell.value)
        if id_cell.formula:
            issues.append(Issue("id_formula", row.row_number, id_text))  # decision 4-2, 4-3
        if not id_text:
            issues.append(Issue("id_empty", row.row_number))
            row_order.append((row.row_number, None))
            continue
        if re.fullmatch(r"\d+", id_text):
            numeric_ids.append(int(id_text))
        key = id_prefix + match_key(id_text)
        if key in seen:
            issues.append(Issue("id_duplicate", row.row_number, id_text, {"first_row": seen[key]}))
            row_order.append((row.row_number, None))
            continue
        seen[key] = row.row_number
        values: dict[str, str] = {}
        formulas: set[str] = set()
        for column_key, index in header.known.items():
            if column_key == "id":
                continue
            cell = row.get(index)
            values[column_key] = cell.value
            if cell.formula:
                formulas.add(column_key)
        passthrough = [[name, row.get(index).value] for index, name in header.passthrough]
        lines.append(SourceLine(row.row_number, id_text, key, values, formulas, passthrough))
        row_order.append((row.row_number, key))
    for line in lines:
        issues.extend(check_tags(line))
        generate = clean_text(line.values.get("generate"))
        if generate and generate.lower() not in GENERATE_SKIP:
            issues.append(Issue("generate_value_unknown", line.row_number, line.id_text, {"value": generate}))
        for key in ("order", "speed", "seed"):
            text = clean_text(line.values.get(key))
            if text:
                try:
                    float(text)
                except ValueError:
                    issues.append(Issue("number_invalid", line.row_number, line.id_text, {"column": key, "value": text}))
        if not clean_text(line.values.get("order")):
            issues.append(Issue("order_empty", line.row_number, line.id_text))
    return ParsedSource(lines, issues, next_id=max(numeric_ids, default=0) + 1, row_order=row_order)


def check_tags(line: SourceLine) -> list[Issue]:
    """Decisions 21-2, 24-3, 3-6."""
    issues: list[Issue] = []
    text = line.values.get("text", "")
    if _ANGLE.search(text) or _SQUARE.search(text):
        issues.append(Issue("tag_in_text", line.row_number, line.id_text))
    reading = line.values.get("reading", "")
    stack: list[str] = []
    for match in _ANGLE.finditer(reading):
        closing, name = match.group(1) == "/", match.group(2).strip().lower()
        if name not in RANGE_TAGS:
            issues.append(Issue("tag_unknown", line.row_number, line.id_text, {"tag": match.group(0)}))
            continue
        if not closing:
            stack.append(name)
        elif stack and stack[-1] == name:
            stack.pop()
        else:
            issues.append(Issue("tag_unmatched_close", line.row_number, line.id_text, {"tag": match.group(0)}))
    for name in stack:
        issues.append(Issue("tag_unclosed", line.row_number, line.id_text, {"tag": f"<{name}>"}))
    for match in _SQUARE.finditer(reading):
        if _JAPANESE.search(match.group(1)):
            issues.append(Issue("tag_japanese", line.row_number, line.id_text, {"tag": match.group(0)}))
    if reading.count("[") != reading.count("]"):
        issues.append(Issue("tag_bracket_unbalanced", line.row_number, line.id_text))
    return issues


@dataclass(frozen=True)
class CharacterInfo:
    display_name: str
    has_voice: bool  # the character decides the voice itself (6-4)
    ref_sets: frozenset[str]
    uses_ref_sets: bool


def check_characters(lines: list[SourceLine], characters: dict[str, CharacterInfo]) -> list[Issue]:
    """Decisions 6-4, 6-15, D-4. Speakers are matched to display names."""
    issues: list[Issue] = []
    unknown: dict[str, dict[str, Any]] = {}
    for line in lines:
        speaker = clean_text(line.values.get("speaker"))
        caption = clean_text(line.values.get("voice_caption"))
        ref_set = clean_text(line.values.get("ref_set_name"))
        character = characters.get(speaker)
        if character is None:
            if speaker:
                entry = unknown.setdefault(speaker, {"rows": 0, "with_voice_caption": 0})
                entry["rows"] += 1
                entry["with_voice_caption"] += 1 if caption else 0
            if ref_set:
                issues.append(Issue("ref_set_without_character", line.row_number, line.id_text, {"name": ref_set}))
            continue
        if ref_set and (not character.uses_ref_sets or ref_set not in character.ref_sets):
            issues.append(Issue("ref_set_unknown", line.row_number, line.id_text, {"name": ref_set, "speaker": speaker}))
        if caption and character.has_voice:
            issues.append(Issue("voice_caption_ignored", line.row_number, line.id_text, {"speaker": speaker}))
    for speaker, counts in unknown.items():
        issues.append(Issue("speaker_unknown", params={"speaker": speaker, **counts}))
    return issues


def editable_keys(header: HeaderMap) -> list[str]:
    return [k for k in EDITABLE if k in header.known]


def result_keys(header: HeaderMap) -> list[str]:
    return [k for k in RESULTS if k in header.known]


__all__ = ["BY_KEY", "CharacterInfo", "Issue", "ParsedSource", "SourceLine", "check_characters", "parse"]
