"""Low-level tabular codec: decoding, delimiter detection, CSV/TSV parsing, cell coercion, and BOM CSV output."""
from __future__ import annotations

import base64
import csv
import io
import re
from collections.abc import Iterable, Sequence
from typing import Any

from app.core.security import sanitize_csv_cell

TRUE_VALUES = frozenset({"1", "true", "yes", "y", "on", "有効", "○", "◯"})
FALSE_VALUES = frozenset({"0", "false", "no", "n", "off", "無効", "×"})
MAX_PREVIEW_ROWS = 5000


def canonical_external_id(raw: str) -> str:
    """Normalize pure-digit external_id by stripping leading zeros so '0001' matches '1'."""
    s = str(raw or "").strip()
    if not s:
        return ""
    if s.isascii() and s.isdigit():
        return str(int(s))
    return s


def format_external_id(raw: str, *, zero_pad_numeric_ids: bool = True, width: int = 4) -> str:
    """Format pure-digit IDs to at least `width` digits (e.g. '5' -> '0005') when enabled."""
    s = str(raw or "").strip()
    if not s:
        return ""
    if zero_pad_numeric_ids and s.isascii() and s.isdigit() and len(s) < width:
        return f"{int(s):0{width}d}"
    return s


def normalize_header(raw: str) -> str:
    cleaned = str(raw or "").replace("\u3000", " ").strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.lower()


def decode_csv_bytes(raw: bytes, encoding: str = "auto") -> tuple[str, str]:
    """Decode raw CSV/TSV bytes using auto-detection (UTF-8-SIG -> UTF-8 -> CP932) or explicit encoding."""
    enc_norm = (encoding or "auto").strip().lower()
    if enc_norm in {"utf-8-sig", "utf8-sig", "utf8bom", "utf-8-bom"}:
        return raw.decode("utf-8-sig"), "utf-8-sig"
    if enc_norm in {"utf-8", "utf8"}:
        text = raw.decode("utf-8")
        if text.startswith("\ufeff"):
            return text[1:], "utf-8-sig"
        return text, "utf-8"
    if enc_norm in {"cp932", "shift_jis", "shift-jis", "sjis"}:
        return raw.decode("cp932"), "cp932"

    # Auto-detect
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig"), "utf-8-sig"
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        return raw.decode("cp932"), "cp932"
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace"), "utf-8"


def detect_delimiter(text: str) -> str:
    sample_lines = [ln for ln in text.splitlines() if ln.strip()][:10]
    if not sample_lines:
        return ","
    total_tabs = sum(ln.count("\t") for ln in sample_lines)
    total_commas = sum(ln.count(",") for ln in sample_lines)
    if total_tabs > 0 and total_tabs >= total_commas:
        return "\t"
    return ","


def parse_tabular_text(text: str, delimiter: str = "auto") -> tuple[list[list[str]], str]:
    """Parse CSV or TSV text into a 2D list of strings using stdlib csv.reader.

    Preserves embedded newlines, quotes, commas/tabs, and leading-zero IDs.
    """
    cleaned = text[1:] if text.startswith("\ufeff") else text
    delim_norm = (delimiter or "auto").strip().lower()
    if delim_norm in {"tab", "tsv", "\t"}:
        actual_delim = "\t"
    elif delim_norm in {"comma", "csv", ","}:
        actual_delim = ","
    else:
        actual_delim = detect_delimiter(cleaned)

    reader = csv.reader(io.StringIO(cleaned, newline=""), delimiter=actual_delim)
    rows: list[list[str]] = [list(row) for row in reader]

    while rows and all(not str(c).strip() for c in rows[-1]):
        rows.pop()

    max_cols = max((len(r) for r in rows), default=0)
    normalized = [r + [""] * (max_cols - len(r)) for r in rows]
    return normalized, actual_delim


def normalize_raw_rows(rows: list[list[Any]]) -> list[list[str]]:
    """Normalize arbitrary 2D rows (e.g., from Google Sheets) to uniform string matrix."""
    out: list[list[str]] = [["" if c is None else str(c) for c in row] for row in rows]
    while out and all(not c.strip() for c in out[-1]):
        out.pop()
    max_cols = max((len(r) for r in out), default=0)
    return [r + [""] * (max_cols - len(r)) for r in out]


def resolve_input_rows(
    *,
    raw_text: str | None = None,
    file_content_base64: str | None = None,
    rows: list[list[Any]] | None = None,
    encoding: str = "auto",
    delimiter: str = "auto",
) -> tuple[list[list[str]], str, str]:
    """Resolve input payload from rows, base64 file bytes, or raw CSV/TSV text."""
    if rows is not None:
        return normalize_raw_rows(rows), "utf-8", "rows"
    if file_content_base64:
        try:
            raw_bytes = base64.b64decode(file_content_base64)
        except Exception as exc:
            raise ValueError(f"Base64 ファイルデータのデコードに失敗しました: {exc}") from exc
        decoded, detected_enc = decode_csv_bytes(raw_bytes, encoding=encoding)
        matrix, actual_delim = parse_tabular_text(decoded, delimiter=delimiter)
        return matrix, detected_enc, actual_delim
    if raw_text is not None:
        matrix, actual_delim = parse_tabular_text(raw_text, delimiter=delimiter)
        return matrix, "utf-8", actual_delim
    raise ValueError("インポート対象のデータ（CSVファイル・TSVテキスト・シート行データ）が指定されていません。")


def parse_float(raw: str, field_label: str, row_num: int, errors: list[dict[str, Any]]) -> float | None:
    s = raw.strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        errors.append(
            {
                "row_number": row_num,
                "severity": "error",
                "code": "invalid_number",
                "message": f"行 {row_num}: {field_label} の数値が不正です（'{s}'）。",
            }
        )
        return None


def parse_int(raw: str, field_label: str, row_num: int, errors: list[dict[str, Any]]) -> int | None:
    s = raw.strip()
    if not s:
        return None
    try:
        return int(s)
    except ValueError:
        errors.append(
            {
                "row_number": row_num,
                "severity": "error",
                "code": "invalid_integer",
                "message": f"行 {row_num}: {field_label} の整数が不正です（'{s}'）。",
            }
        )
        return None


def parse_bool(raw: str) -> bool | None:
    s = str(raw or "").strip().lower()
    if not s:
        return None
    if s in TRUE_VALUES:
        return True
    if s in FALSE_VALUES:
        return False
    return None


def write_csv_rows(
    headers: Sequence[Any],
    rows: Iterable[Sequence[Any]],
    *,
    delimiter: str = ",",
    escape_csv_formulas: bool = False,
) -> str:
    """Serialize headers and rows into a UTF-8 BOM + CRLF CSV/TSV string."""
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=delimiter, lineterminator="\r\n")
    writer.writerow(list(headers))
    for row in rows:
        if escape_csv_formulas:
            writer.writerow([sanitize_csv_cell(v, escape_formulas=True) for v in row])
        else:
            writer.writerow(list(row))
    return "\ufeff" + buf.getvalue()
