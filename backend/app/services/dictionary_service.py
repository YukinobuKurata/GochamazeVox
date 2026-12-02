"""TTS-engine-independent user dictionary & inline ruby text preprocessing engine.

Design invariants:
- Deterministic single-pass non-chaining replacement on source text spans.
- Never mutates original_text or subtitle text.
- Inline ruby syntax (e.g. ``|赤い花《レッドフラワー》``, ``｜赤い花《レッドフラワー》``,
  or kanji-only ``漢字《かんじ》``) has highest precedence (tier 0), is always
  resolved to its reading even when dictionary rules are disabled, and is never
  re-replaced by dictionary rules.
- Longer surface match wins at the same start offset.
- Strict 6-tier precedence for identical surfaces:
  1. dialogue_character override (tier 1)
  2. dialogue override (tier 2)
  3. project dictionary (tier 3)
  4. character/preset dictionary (tier 4)
  5. domain dictionary (tier 5)
  6. global dictionary (tier 6)
- Preserves emojis, ZWJ sequences, punctuation, and newlines.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

DICTIONARY_ENGINE_VERSION = "1.1.0"

# Supports:
#   - Explicit vertical bar (half/full width): |赤い花《レッドフラワー》 / ｜赤い花《レッドフラワー》
#   - Kanji-only shorthand without bar: 漢字《かんじ》
RUBY_PATTERN = re.compile(
    r"(?:[|｜]([^|｜《》\r\n]+?)|([一-龥々ヶ〆ヵ]+))《([^《》\r\n]+?)》"
)

SCOPE_TO_TIER: dict[str, int] = {
    "dialogue_character_override": 1,
    "dialogue_override": 2,
    "project": 3,
    "character": 4,
    "domain": 5,
    "global": 6,
}


@dataclass(frozen=True)
class RubySpan:
    start: int
    end: int
    base: str
    reading: str
    raw: str


def find_ruby_spans(text: str) -> list[RubySpan]:
    """Find all non-overlapping inline ruby expressions in text."""
    if not text or "《" not in text:
        return []
    spans: list[RubySpan] = []
    for m in RUBY_PATTERN.finditer(text):
        base = m.group(1) if m.group(1) is not None else m.group(2)
        reading = m.group(3)
        spans.append(
            RubySpan(
                start=m.start(),
                end=m.end(),
                base=base,
                reading=reading,
                raw=m.group(0),
            )
        )
    return spans


def strip_ruby_to_subtitle(text: str) -> str:
    """Convert ruby-annotated text into plain subtitle display text (keeping base only)."""
    if not text or "《" not in text:
        return text
    return RUBY_PATTERN.sub(lambda m: m.group(1) if m.group(1) is not None else m.group(2), text)


def resolve_ruby_to_tts(text: str) -> str:
    """Convert ruby-annotated text into spoken reading text (keeping reading only)."""
    if not text or "《" not in text:
        return text
    return RUBY_PATTERN.sub(lambda m: m.group(3), text)


@dataclass(frozen=True)
class DictionaryRule:
    entry_id: str
    dictionary_id: str
    dictionary_name: str
    dictionary_version: int
    surface: str
    reading: str
    tier: int
    priority: int = 100  # lower number = higher priority within same dictionary/tier
    match_type: str = "exact"  # exact | word_boundary | case_insensitive
    dict_priority: int = 100  # lower number = higher priority among dictionaries in same tier


@dataclass(frozen=True)
class AppliedReplacement:
    entry_id: str
    dictionary_id: str
    dictionary_name: str
    surface: str
    matched_text: str
    reading: str
    start: int
    end: int
    tier: int


@dataclass(frozen=True)
class RuleConflict:
    surface: str
    tier: int
    priority: int
    candidates: list[dict[str, Any]]


@dataclass
class DictionaryApplyResult:
    source_text: str
    resolved_text: str
    applied: list[AppliedReplacement] = field(default_factory=list)
    conflicts: list[RuleConflict] = field(default_factory=list)
    dictionary_versions: dict[str, int] = field(default_factory=dict)
    engine_version: str = DICTIONARY_ENGINE_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_text": self.source_text,
            "resolved_text": self.resolved_text,
            "applied": [asdict(a) for a in self.applied],
            "conflicts": [asdict(c) for c in self.conflicts],
            "dictionary_versions": dict(self.dictionary_versions),
            "engine_version": self.engine_version,
        }


def _is_ascii_word_char(ch: str) -> bool:
    return ch.isascii() and (ch.isalnum() or ch == "_")


def _matches_at(text: str, pos: int, rule: DictionaryRule) -> str | None:
    surface = rule.surface
    end = pos + len(surface)
    if end > len(text):
        return None
    segment = text[pos:end]
    if rule.match_type == "case_insensitive":
        if segment.lower() != surface.lower():
            return None
        return segment
    if segment != surface:
        return None
    if rule.match_type == "word_boundary":
        if pos > 0 and _is_ascii_word_char(text[pos - 1]) and _is_ascii_word_char(surface[0]):
            return None
        if end < len(text) and _is_ascii_word_char(text[end]) and _is_ascii_word_char(surface[-1]):
            return None
    return segment


def detect_rule_conflicts(rules: list[DictionaryRule]) -> list[RuleConflict]:
    """Detect conflicting readings for identical surface at the exact same tier and priority."""
    grouped: dict[tuple[str, int, int, int], list[DictionaryRule]] = {}
    for r in rules:
        if not r.surface:
            continue
        key = (
            r.surface.lower() if r.match_type == "case_insensitive" else r.surface,
            r.tier,
            r.dict_priority,
            r.priority,
        )
        grouped.setdefault(key, []).append(r)

    conflicts: list[RuleConflict] = []
    for (surf, tier, _dict_priority, priority), group in grouped.items():
        distinct_readings = {g.reading for g in group}
        if len(distinct_readings) > 1:
            conflicts.append(
                RuleConflict(
                    surface=surf,
                    tier=tier,
                    priority=priority,
                    candidates=[
                        {
                            "entry_id": g.entry_id,
                            "dictionary_id": g.dictionary_id,
                            "dictionary_name": g.dictionary_name,
                            "reading": g.reading,
                            "tier": g.tier,
                            "dict_priority": g.dict_priority,
                            "priority": g.priority,
                        }
                        for g in group
                    ],
                )
            )
    return conflicts


def detect_surface_duplicates(rules: list[DictionaryRule]) -> list[dict[str, Any]]:
    """Return surfaces defined multiple times across rules, flagging hard conflicts vs prioritized overrides."""
    grouped: dict[str, list[DictionaryRule]] = {}
    for r in rules:
        if not r.surface:
            continue
        key = r.surface.lower() if r.match_type == "case_insensitive" else r.surface
        grouped.setdefault(key, []).append(r)

    duplicates: list[dict[str, Any]] = []
    for surf, group in grouped.items():
        if len(group) <= 1:
            continue
        ordered = sorted(group, key=lambda r: (r.tier, r.dict_priority, r.priority, r.entry_id))
        top = ordered[0]
        same_top_rank = [
            g
            for g in ordered
            if (g.tier, g.dict_priority, g.priority) == (top.tier, top.dict_priority, top.priority)
        ]
        is_conflict = len({g.reading for g in same_top_rank}) > 1
        duplicates.append(
            {
                "surface": surf,
                "is_conflict": is_conflict,
                "winner_entry_id": top.entry_id,
                "winner_reading": top.reading,
                "winner_dictionary_name": top.dictionary_name,
                "entries": [
                    {
                        "entry_id": g.entry_id,
                        "dictionary_id": g.dictionary_id,
                        "dictionary_name": g.dictionary_name,
                        "reading": g.reading,
                        "tier": g.tier,
                        "dict_priority": g.dict_priority,
                        "priority": g.priority,
                        "match_type": g.match_type,
                    }
                    for g in ordered
                ],
            }
        )
    duplicates.sort(key=lambda d: (not d["is_conflict"], d["surface"]))
    return duplicates


def apply_dictionary_rules(
    text: str,
    rules: list[DictionaryRule],
    *,
    excluded_entry_ids: set[str] | None = None,
    enabled: bool = True,
    resolve_ruby: bool = True,
) -> DictionaryApplyResult:
    """Apply inline ruby (tier 0) and dictionary rules in a single left-to-right non-chaining pass."""
    dict_versions: dict[str, int] = {}
    active_rules: list[DictionaryRule] = []
    excluded = excluded_entry_ids or set()
    for r in rules:
        if not r.surface or r.entry_id in excluded:
            continue
        active_rules.append(r)
        dict_versions[r.dictionary_id] = r.dictionary_version

    conflicts = detect_rule_conflicts(active_rules)
    ruby_spans = find_ruby_spans(text) if (resolve_ruby and text) else []

    if not text or ((not enabled or not active_rules) and not ruby_spans):
        return DictionaryApplyResult(
            source_text=text,
            resolved_text=text,
            applied=[],
            conflicts=conflicts,
            dictionary_versions=dict_versions,
        )

    ruby_by_start: dict[int, RubySpan] = {sp.start: sp for sp in ruby_spans}

    # Sort deterministically:
    # 1. Longest surface first (so "神社本庁" beats "神社" beats "神" at same start position)
    # 2. Higher tier precedence (lower tier integer)
    # 3. Higher priority (lower priority integer)
    # 4. Stable tie-breaker by entry_id
    ordered = (
        sorted(
            active_rules,
            key=lambda r: (-len(r.surface), r.tier, r.dict_priority, r.priority, r.entry_id),
        )
        if enabled
        else []
    )

    out_parts: list[str] = []
    applied: list[AppliedReplacement] = []
    pos = 0
    n = len(text)
    ruby_idx = 0
    num_ruby = len(ruby_spans)

    while pos < n:
        while ruby_idx < num_ruby and ruby_spans[ruby_idx].end <= pos:
            ruby_idx += 1

        # 1. Inline ruby has absolute precedence (tier 0) and is never re-replaced
        ruby_sp = ruby_by_start.get(pos)
        if ruby_sp is not None:
            out_parts.append(ruby_sp.reading)
            applied.append(
                AppliedReplacement(
                    entry_id=f"ruby:{ruby_sp.start}",
                    dictionary_id="ruby",
                    dictionary_name="振り仮名（ルビ）",
                    surface=ruby_sp.base,
                    matched_text=ruby_sp.raw,
                    reading=ruby_sp.reading,
                    start=ruby_sp.start,
                    end=ruby_sp.end,
                    tier=0,
                )
            )
            pos = ruby_sp.end
            continue

        # 2. Dictionary rules (must not cross into an upcoming ruby span)
        next_ruby_start = ruby_spans[ruby_idx].start if ruby_idx < num_ruby else n
        matched_rule: DictionaryRule | None = None
        matched_seg: str | None = None
        for rule in ordered:
            seg = _matches_at(text, pos, rule)
            if seg is not None and (pos + len(seg)) <= next_ruby_start:
                matched_rule = rule
                matched_seg = seg
                break

        if matched_rule is not None and matched_seg is not None:
            end = pos + len(matched_seg)
            out_parts.append(matched_rule.reading)
            applied.append(
                AppliedReplacement(
                    entry_id=matched_rule.entry_id,
                    dictionary_id=matched_rule.dictionary_id,
                    dictionary_name=matched_rule.dictionary_name,
                    surface=matched_rule.surface,
                    matched_text=matched_seg,
                    reading=matched_rule.reading,
                    start=pos,
                    end=end,
                    tier=matched_rule.tier,
                )
            )
            pos = end
        else:
            out_parts.append(text[pos])
            pos += 1

    return DictionaryApplyResult(
        source_text=text,
        resolved_text="".join(out_parts),
        applied=applied,
        conflicts=conflicts,
        dictionary_versions=dict_versions,
    )
