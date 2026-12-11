"""The common shape of a read source script (docs/SYNC_DESIGN.md chapter 2)."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Cell:
    value: str
    formula: bool = False


@dataclass(frozen=True)
class SheetRow:
    row_number: int  # 1-based row number in the sheet (the header is row 1)
    cells: tuple[Cell, ...]

    def get(self, index: int | None) -> Cell:
        if index is None or index >= len(self.cells):
            return Cell("")
        return self.cells[index]

    def is_empty(self) -> bool:
        return all(not c.value.strip() for c in self.cells)


@dataclass
class SheetTable:
    header: list[str]
    rows: list[SheetRow]  # every row after the header, empty rows included
    meta: dict[str, Any] = field(default_factory=dict)  # format details (encoding, newline, ...)


def cell_text(value: Any) -> str:
    """A spreadsheet value as the text the user sees. Whole numbers lose ".0" (an ID 1.0 is "1")."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return repr(value)
    if isinstance(value, dt.datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, dt.date | dt.time):
        return value.isoformat()
    return str(value).replace("\r\n", "\n").replace("\r", "\n")
