"""Compatibility facade for tabular script import/export services.

The implementation is layered under `app.services.tabular`:
- `codec.py`: encoding/delimiter detection, CSV/TSV parsing, cell coercion, BOM CSV writer
- `catalog.py`: field labels, header aliases, built-in mapping presets
- `parser.py`: format/column auto-detection, mapping normalization, Wide/Long row extraction
- `diff.py`: re-import diff calculation, duplicate/source matching, import planning & preview
- `apply.py`: DB commit & staleness synchronization
- `export.py`: Wide/Long CSV export & sample template generation
"""
from __future__ import annotations

from typing import Any

from app.services.repository import StudioRepository
from app.services.tabular.apply import commit_tabular_import
from app.services.tabular.catalog import (
    BUILTIN_IMPORT_MAPPINGS,
    CHARACTER_COLUMN_RE,
    CHARACTER_FIELD_LABELS,
    DIALOGUE_FIELD_LABELS,
    DIALOGUE_HEADER_ALIASES,
    LONG_ASSIGNMENT_FIELD_LABELS,
    LONG_HEADER_ALIASES,
    WIDE_A_TO_P_HEADERS,
)
from app.services.tabular.codec import (
    FALSE_VALUES,
    MAX_PREVIEW_ROWS,
    TRUE_VALUES,
    decode_csv_bytes,
    normalize_header,
    normalize_raw_rows,
    parse_tabular_text,
    resolve_input_rows,
)
from app.services.tabular.diff import preview_tabular_import as _preview_tabular_import
from app.services.tabular.export import build_csv_template, export_project_to_csv
from app.services.tabular.parser import detect_format_and_mapping

_normalize_header = normalize_header


def preview_tabular_import(
    repo: StudioRepository,
    project_id: str,
    **kwargs: Any,
) -> dict[str, Any]:
    """Preview a tabular import, forwarding facade-level MAX_PREVIEW_ROWS."""
    kwargs.setdefault("max_preview_rows", MAX_PREVIEW_ROWS)
    return _preview_tabular_import(repo, project_id, **kwargs)


__all__ = [
    "BUILTIN_IMPORT_MAPPINGS",
    "CHARACTER_COLUMN_RE",
    "CHARACTER_FIELD_LABELS",
    "DIALOGUE_FIELD_LABELS",
    "DIALOGUE_HEADER_ALIASES",
    "FALSE_VALUES",
    "LONG_ASSIGNMENT_FIELD_LABELS",
    "LONG_HEADER_ALIASES",
    "MAX_PREVIEW_ROWS",
    "TRUE_VALUES",
    "WIDE_A_TO_P_HEADERS",
    "_normalize_header",
    "build_csv_template",
    "commit_tabular_import",
    "decode_csv_bytes",
    "detect_format_and_mapping",
    "export_project_to_csv",
    "normalize_raw_rows",
    "parse_tabular_text",
    "preview_tabular_import",
    "resolve_input_rows",
]
