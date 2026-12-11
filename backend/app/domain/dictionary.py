"""Apply a dictionary to speech text while preserving Irodori-TTS tags."""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

_PROTECTED = re.compile(r"\[[^\[\]]*\]|<[^<>]*>|[｜|][^｜|《》\[<>\n]+《(?P<ruby>[^《》\n]+)》")
_WORD = "[a-zA-Z0-9_]"


@dataclass(frozen=True)
class Entry:
    id: str
    surface: str
    reading: str
    match_mode: str = "exact"
    enabled: bool = True


@dataclass(frozen=True)
class Reading:
    source: str
    text: str
    applied: frozenset[str]
    spans: tuple[tuple[int, int], ...] = ()


class Matcher:
    def __init__(self, entries: Iterable[Entry]) -> None:
        by_surface: dict[str, Entry] = {}
        for entry in entries:
            if entry.enabled and entry.surface:
                by_surface.setdefault(entry.surface, entry)
        self.entries = sorted(by_surface.values(), key=lambda entry: -len(entry.surface))
        alternatives = []
        for index, entry in enumerate(self.entries):
            pattern = re.escape(entry.surface)
            if entry.match_mode == "word_boundary":
                pattern = rf"(?<!{_WORD}){pattern}(?!{_WORD})"
            elif entry.match_mode == "case_insensitive":
                pattern = rf"(?i:{pattern})"
            alternatives.append(f"(?P<e{index}>{pattern})")
        self.pattern = re.compile("|".join(alternatives)) if alternatives else None

    def apply(self, source: str, *, with_spans: bool = False) -> Reading:
        hits: set[str] = set()
        spans: list[tuple[int, int]] = []
        output: list[str] = []
        position = 0

        def append(value: str, changed: bool = False) -> None:
            nonlocal position
            output.append(value)
            if with_spans and changed and value:
                spans.append((position, position + len(value)))
            position += len(value)

        def plain(value: str) -> None:
            offset = 0
            if self.pattern:
                for match in self.pattern.finditer(value):
                    entry = self.entries[int(match.lastgroup[1:])]
                    hits.add(entry.id)
                    append(value[offset:match.start()])
                    append(entry.reading, entry.reading != match[0])
                    offset = match.end()
            append(value[offset:])

        end = 0
        for match in _PROTECTED.finditer(source):
            plain(source[end:match.start()])
            ruby = match["ruby"]
            append(ruby if ruby is not None else match[0], ruby is not None)
            end = match.end()
        plain(source[end:])
        return Reading(source, "".join(output), frozenset(hits), tuple(spans))
