"""Comparing and writing values (docs/SYNC_DESIGN.md 1-1, 4-2).

S, B and A are compared after normalizing: spaces around removed, newlines as "\\n", numbers
as numbers ("10" equals "10.0"), and the generate column as a yes/no.
"""
from __future__ import annotations

import math
from typing import Any

from app.sync.columns import BY_KEY, GENERATE_SKIP


def clean_text(value: str | None) -> str:
    return (value or "").replace("\r\n", "\n").replace("\r", "\n").strip()


def parse_number(value: str | None) -> float | None:
    text = clean_text(value)
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def generate_flag(value: str | None) -> bool:
    return clean_text(value).lower() not in GENERATE_SKIP


def normalize(key: str, value: str | None) -> Any:
    """The comparable form of a cell value (S or B, both written as text)."""
    if key == "generate":
        return generate_flag(value)
    if BY_KEY[key].numeric:
        text = clean_text(value)
        number = parse_number(text)
        return number if number is not None else text  # keep a typo visible as a change
    return clean_text(value)


def app_value(key: str, line: dict[str, Any]) -> Any:
    """The comparable form of the app's value (A)."""
    if key == "order":
        return float(line["order_value"])
    if key == "generate":
        return bool(line["generate"])
    if key in ("speed", "seed"):
        value = line[key]
        return float(value) if value is not None else ""
    return clean_text(line[key])


def number_text(number: float | int | None, like: str = "") -> str:
    """A number as text in the sheet's style (10 stays 10, not 10.0; decision 4-7)."""
    if number is None:
        return ""
    if float(number).is_integer() and "." not in like:
        return str(int(number))
    text = repr(float(number))
    return text[:-2] if text.endswith(".0") and "." not in like else text


def app_text(key: str, line: dict[str, Any]) -> str:
    """The app's value as the text a sheet would show (stored as the baseline after writing)."""
    if key == "order":
        return number_text(line["order_value"], line.get("order_text") or "")
    if key == "generate":
        return "" if line["generate"] else GENERATE_SKIP[0]
    if key in ("speed", "seed"):
        return number_text(line[key]) if line[key] is not None else ""
    return clean_text(line[key])


def cell_value(key: str, text: str) -> str | int | float | None:
    """The typed value to write: numbers as numbers, text as text, empty as None."""
    if text == "":
        return None
    if BY_KEY[key].numeric:
        number = parse_number(text)
        if number is not None:
            return int(number) if number.is_integer() and "." not in text else number
    return text


def same(key: str, a: Any, b: Any) -> bool:
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, rel_tol=0, abs_tol=1e-9)
    return a == b


def state(key: str, s: Any, b: Any, a: Any) -> str:
    """unchanged / source_only / app_only / both_same / conflict (SYNC_DESIGN 1-1)."""
    s_changed = not same(key, s, b)
    a_changed = not same(key, a, b)
    if not s_changed and not a_changed:
        return "unchanged"
    if s_changed and not a_changed:
        return "source_only"
    if a_changed and not s_changed:
        return "app_only"
    return "both_same" if same(key, s, a) else "conflict"


def line_fields(key: str, text: str) -> dict[str, Any] | None:
    """Database fields for a source column value, or None when a numeric cell is invalid."""
    if key == "order":
        number = parse_number(text)
        return None if number is None else {"order_value": number, "order_text": clean_text(text)}
    if key == "generate":
        return {"generate": int(generate_flag(text))}
    if key in ("speed", "seed"):
        if not clean_text(text):
            return {key: None}
        number = parse_number(text)
        if number is None:
            return None
        return {key: int(number) if key == "seed" else number}
    return {key: clean_text(text)}
