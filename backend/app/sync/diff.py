"""Import and write-back differences (docs/SYNC_DESIGN.md chapters 3 and 4).

Pure functions: the service reads the source and the database and applies what these return.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.db.database import loads_json
from app.services.repo import match_key
from app.sync.checks import Issue, ParsedSource, SourceLine
from app.sync.columns import EDITABLE, RESULTS, HeaderMap, display_name
from app.sync.values import (
    app_text,
    app_value,
    cell_value,
    clean_text,
    normalize,
    parse_number,
    same,
    state,
)


def _conflict_id(line_id: str, key: str) -> str:
    return f"{line_id}:{key}"


def match_source_lines(
    parsed: ParsedSource, app_lines: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    by_key = {line["match_key"]: line for line in app_lines}
    matched = {source.key: by_key[source.key] for source in parsed.lines if source.key in by_key}
    claimed = {line["id"] for line in matched.values()}
    # App-created lines start with an unprefixed key. The source ID still denotes
    # the same line when an append reached the sheet before its baseline could be saved.
    for source in parsed.lines:
        if source.key in matched:
            continue
        raw_key = match_key(source.id_text)
        line = by_key.get(raw_key)
        if (line is not None and line["origin"] == "app" and line["id"] not in claimed
                and match_key(line["source_id_text"]) == raw_key):
            matched[source.key] = line
            claimed.add(line["id"])
    return matched


# --- import -----------------------------------------------------------------------------------


@dataclass
class ImportDiff:
    new: list[SourceLine] = field(default_factory=list)
    changes: list[dict[str, Any]] = field(default_factory=list)  # voice or order changed in the source
    passthrough: list[dict[str, Any]] = field(default_factory=list)  # pass-through columns changed
    gone: list[dict[str, Any]] = field(default_factory=list)
    restored: list[dict[str, Any]] = field(default_factory=list)
    conflicts: list[dict[str, Any]] = field(default_factory=list)
    settle: list[tuple[str, str, str]] = field(default_factory=list)  # (line id, key, S) baseline only
    matched: dict[str, SourceLine] = field(default_factory=dict)  # line id -> source line
    issues: list[Issue] = field(default_factory=list)


def import_diff(
    parsed: ParsedSource,
    header: HeaderMap,
    app_lines: list[dict[str, Any]],
    baselines: dict[str, dict[str, str]],
) -> ImportDiff:
    diff = ImportDiff()
    by_key = match_source_lines(parsed, app_lines)
    keys = [k for k in EDITABLE if k in header.known]
    seen: set[str] = set()
    for source in parsed.lines:
        line = by_key.get(source.key)
        if line is None:
            diff.new.append(source)
            continue
        seen.add(line["id"])
        if line["deleted_at"]:
            continue  # deleted in the app; the source keeps the row (decision 3-2d (6))
        diff.matched[line["id"]] = source
        base = baselines.get(line["id"], {})
        changed = []
        for key in keys:
            s_text = source.values.get(key, "")
            s = normalize(key, s_text)
            a = app_value(key, line)
            b = normalize(key, base[key]) if key in base else a  # a new column: the app did not change it
            result = state(key, s, b, a)
            if result == "source_only":
                changed.append({"key": key, "before": app_text(key, line), "after": clean_text(s_text)})
            elif result == "conflict":
                diff.conflicts.append({
                    "conflict_id": _conflict_id(line["id"], key), "line_id": line["id"], "id": source.id_text,
                    "row": source.row_number, "key": key, "app": app_text(key, line), "source": clean_text(s_text),
                })
            elif result == "both_same" or (result == "unchanged" and key not in base):
                diff.settle.append((line["id"], key, clean_text(s_text)))
        if changed:
            diff.changes.append({"line_id": line["id"], "id": source.id_text, "row": source.row_number, "columns": changed})
        # Empty cells do not count: a line added in the app has no pass-through record, and the
        # same line in the sheet has empty cells in those columns.
        old = {name: value for name, value in loads_json(line["passthrough_json"], []) if clean_text(value)}
        new = {name: value for name, value in source.passthrough if clean_text(value)}
        if old != new:
            names = [name for name in new if old.get(name) != new[name]]
            names += [name for name in old if name not in new]
            diff.passthrough.append({"line_id": line["id"], "id": source.id_text, "columns": names})
        for key in RESULTS:
            if key in header.known and key in base and not same(key, normalize(key, source.values.get(key)), normalize(key, base[key])):
                diff.issues.append(Issue("result_column_edited", source.row_number, source.id_text, {"column": key}))
        if not line["in_source"]:
            diff.restored.append({"line_id": line["id"], "id": source.id_text})
    for line in app_lines:
        if line["id"] in seen or line["deleted_at"] or not line["in_source"]:
            continue
        if line["origin"] == "app" and "id" not in baselines.get(line["id"], {}):
            continue  # added in the app and not written back yet
        diff.gone.append({"line_id": line["id"], "id": line["source_id_text"], "speaker": line["speaker"], "text": line["text"]})
    return diff


# --- write-back -------------------------------------------------------------------------------


@dataclass
class WritebackDiff:
    writes: list[dict[str, Any]] = field(default_factory=list)  # app_only cells and result cells
    conflicts: list[dict[str, Any]] = field(default_factory=list)
    source_changed: list[dict[str, Any]] = field(default_factory=list)  # import first
    unwritable: list[dict[str, Any]] = field(default_factory=list)  # formula cells
    new_headers: list[tuple[int, str, str]] = field(default_factory=list)  # (index, key, name)
    appended: list[dict[str, Any]] = field(default_factory=list)


def writeback_diff(
    parsed: ParsedSource,
    header: HeaderMap,
    width: int,
    app_lines: list[dict[str, Any]],
    baselines: dict[str, dict[str, str]],
    results: dict[str, dict[str, str]],
) -> WritebackDiff:
    """``results``: line id -> {result key: text} computed by the app (decisions 3-2f to 3-2j)."""
    diff = WritebackDiff()
    matched = match_source_lines(parsed, app_lines)
    sources = {matched[s.key]["id"]: s for s in parsed.lines if s.key in matched}
    source_ids = {match_key(s.id_text) for s in parsed.lines}
    columns = dict(header.known)
    next_index = width
    wanted_results = [k for k in RESULTS if any(results.get(l["id"], {}).get(k) for l in app_lines)]
    for key in RESULTS:
        if key not in columns and key in wanted_results:
            columns[key] = next_index
            diff.new_headers.append((next_index, key, display_name(key, header.english)))
            next_index += 1
    editable = [k for k in EDITABLE if k in columns]
    live = [l for l in app_lines if not l["deleted_at"]]
    for line in live:
        source = sources.get(line["id"])
        base = baselines.get(line["id"], {})
        if source is None:
            if line["origin"] == "app" and "id" not in base and match_key(line["source_id_text"]) not in source_ids:
                diff.appended.append(_appended(line, columns, results.get(line["id"], {})))
            continue
        for key in editable:
            s_text = source.values.get(key, "")
            s, a = normalize(key, s_text), app_value(key, line)
            if key in base:
                b = normalize(key, base[key])
            elif line["origin"] == "app" and "id" not in base:
                b = a  # a matching row already exists; review its differences through import
            else:
                b = s  # a new column: the source did not change it
            result = state(key, s, b, a)
            cell = {"line_id": line["id"], "id": source.id_text, "row": source.row_number, "key": key,
                    "column": columns[key], "source": clean_text(s_text), "app": app_text(key, line)}
            if result in ("app_only", "conflict") and key in source.formulas:
                diff.unwritable.append(cell)
            elif result == "app_only":
                diff.writes.append({**cell, "kind": "edit", "value": cell["app"]})
            elif result == "conflict":
                diff.conflicts.append({**cell, "conflict_id": _conflict_id(line["id"], key)})
            elif result == "source_only":
                diff.source_changed.append(cell)
        for key in RESULTS:
            if key not in columns:
                continue
            value = results.get(line["id"], {}).get(key, "")
            current = source.values.get(key, "") if key in header.known else ""
            if same(key, normalize(key, value), normalize(key, current)):
                continue
            cell = {"line_id": line["id"], "id": source.id_text, "row": source.row_number, "key": key,
                    "column": columns[key], "source": clean_text(current), "app": value, "kind": "result", "value": value}
            if key in source.formulas:
                diff.unwritable.append(cell)
            else:
                diff.writes.append(cell)
    return diff


def _appended(line: dict[str, Any], columns: dict[str, int], results: dict[str, str]) -> dict[str, Any]:
    values: dict[int, Any] = {}
    texts: dict[str, str] = {"id": line["source_id_text"]}
    if "id" in columns:
        values[columns["id"]] = cell_value("order", line["source_id_text"]) if line["source_id_text"].isdigit() else line["source_id_text"]
    for key in EDITABLE:
        if key in columns:
            text = app_text(key, line)
            texts[key] = text
            values[columns[key]] = cell_value(key, text)
    for key in RESULTS:
        if key in columns:
            text = results.get(key, "")
            texts[key] = text
            values[columns[key]] = cell_value(key, text)
    return {"line_id": line["id"], "id": line["source_id_text"], "order": float(line["order_value"]),
            "values": values, "texts": texts, "speaker": line["speaker"], "text": line["text"]}


def template_row(order: float, parsed: ParsedSource, app_lines: list[dict[str, Any]]) -> int | None:
    """The row of the line just before ``order`` in script order (decision 27-8)."""
    by_key = {l["match_key"]: l for l in app_lines}
    best: tuple[float, int] | None = None
    first: tuple[float, int] | None = None
    for source in parsed.lines:
        line = by_key.get(source.key)
        value = float(line["order_value"]) if line else parse_number(source.values.get("order"))
        if value is None:
            continue
        if value < order and (best is None or value > best[0]):
            best = (value, source.row_number)
        if first is None or value < first[0]:
            first = (value, source.row_number)
    chosen = best or first
    return chosen[1] if chosen else None


# --- Google row order (decision 27-5, SYNC_DESIGN 5-2) ------------------------------------------


@dataclass(frozen=True)
class Move:
    start: int  # 0-based grid row index (the header is 0)
    end: int  # exclusive
    destination: int  # before removal, as the Sheets API expects


def reorder_moves(row_order: list[tuple[int, str | None]], order_of: dict[str, float]) -> tuple[list[Move], list[str]]:
    """Moves that put the ID rows in ``order_of`` order with as few moves as possible.

    ``row_order``: every data row (row number, key or None) in the sheet's current order, appended
    rows included. Rows without an ID move with the ID row above them; rows above the first ID row
    stay. Returns the moves and the keys that move.
    """
    blocks: list[tuple[str, int]] = []  # (key, size)
    first_row: int | None = None
    for row_number, key in row_order:
        if key is None:
            if blocks:
                blocks[-1] = (blocks[-1][0], blocks[-1][1] + 1)
            continue
        if first_row is None:
            first_row = row_number
        blocks.append((key, 1))
    if not blocks or first_row is None:
        return [], []
    current = [k for k, _ in blocks]
    size = dict(blocks)
    desired = sorted(current, key=lambda k: (order_of.get(k, float("inf")), current.index(k)))
    if desired == current:
        return [], []
    keep = _longest_kept(current, desired)
    moves: list[Move] = []
    moved: list[str] = []
    base = first_row - 1  # 0-based index of the first ID row
    for i, key in enumerate(desired):
        if key in keep:
            continue
        start = base + sum(size[k] for k in current[: current.index(key)])
        end = start + size[key]
        if i == 0:
            destination = base
            current.remove(key)
            current.insert(0, key)
        else:
            previous = desired[i - 1]
            p = current.index(previous)
            destination = base + sum(size[k] for k in current[: p + 1])
            current.remove(key)
            current.insert(current.index(previous) + 1, key)
        if destination in (start, end):
            continue  # already in place
        moves.append(Move(start, end, destination))
        moved.append(key)
    return moves, moved


def _longest_kept(current: list[str], desired: list[str]) -> set[str]:
    """The longest subsequence of ``current`` that is already in desired order (patience sorting)."""
    rank = {k: i for i, k in enumerate(desired)}
    seq = [rank[k] for k in current]
    tails: list[int] = []
    tails_index: list[int] = []
    parent = [-1] * len(seq)
    import bisect

    for i, value in enumerate(seq):
        pos = bisect.bisect_left(tails, value)
        if pos == len(tails):
            tails.append(value)
            tails_index.append(i)
        else:
            tails[pos] = value
            tails_index[pos] = i
        parent[i] = tails_index[pos - 1] if pos > 0 else -1
    result: set[str] = set()
    i = tails_index[-1] if tails_index else -1
    while i >= 0:
        result.add(current[i])
        i = parent[i]
    return result
