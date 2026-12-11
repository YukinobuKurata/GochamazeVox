"""What a write-back changes in the source script, independent of the format."""
from __future__ import annotations

from dataclasses import dataclass, field

Value = str | int | float | None  # None writes an empty cell


@dataclass(frozen=True)
class CellWrite:
    row_number: int
    column: int  # 0-based column index
    value: Value


@dataclass(frozen=True)
class AppendRow:
    line_id: str
    values: dict[int, Value]  # column index -> value
    template_row: int | None  # copy the formatting of this row (decision 27-8)


@dataclass
class WritePlan:
    cells: list[CellWrite] = field(default_factory=list)
    new_headers: list[tuple[int, str]] = field(default_factory=list)  # (column index, name)
    appended: list[AppendRow] = field(default_factory=list)

    def is_empty(self) -> bool:
        return not (self.cells or self.new_headers or self.appended)


def is_formula_like(text: str) -> bool:
    """Text a spreadsheet would treat as a formula (docs/ARCHITECTURE.md chapter 8)."""
    return text[:1] in ("=", "+", "-", "@")
