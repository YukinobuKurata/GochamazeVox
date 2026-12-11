"""Excel (.xlsx): read values and formulas; write values only (decisions 27-2, 27-3, 27-6).

Writing: refuse while Excel has the file open, back it up first, change only the planned cells,
save to a temporary file in the same folder and swap it in. Rows are never moved.
"""
from __future__ import annotations

import os
import shutil
from copy import copy
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.worksheet.worksheet import Worksheet

from app.sources.csv_source import SourceReadError
from app.sources.plan import WritePlan
from app.sources.table import Cell, SheetRow, SheetTable, cell_text

READ_ONLY_SUFFIXES = (".xlsm",)  # 0.9 does not write macro workbooks (SYNC_DESIGN 5-3)


def _load(path: Path, *, data_only: bool) -> openpyxl.Workbook:
    try:
        return openpyxl.load_workbook(path, data_only=data_only)
    except PermissionError as exc:
        raise SourceReadError("source_locked", path=str(path)) from exc
    except (OSError, ValueError, KeyError) as exc:
        raise SourceReadError("source_unreadable", detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - openpyxl raises many kinds for broken files
        raise SourceReadError("source_unreadable", detail=f"{type(exc).__name__}: {exc}") from exc


def sheet_names(path: Path) -> list[str]:
    try:
        workbook = openpyxl.load_workbook(path, read_only=True)
    except PermissionError as exc:
        raise SourceReadError("source_locked", path=str(path)) from exc
    try:
        return list(workbook.sheetnames)
    finally:
        workbook.close()


def _sheet(workbook: openpyxl.Workbook, name: str) -> Worksheet:
    if name not in workbook.sheetnames:
        raise SourceReadError("sheet_not_found", sheet=name)
    return workbook[name]


def last_data_row(sheet: Worksheet) -> int:
    for row in range(sheet.max_row, 0, -1):
        if any(sheet.cell(row, col).value not in (None, "") for col in range(1, sheet.max_column + 1)):
            return row
    return 0


def read(path: Path, sheet_name: str) -> SheetTable:
    formulas = _sheet(_load(path, data_only=False), sheet_name)
    values = _sheet(_load(path, data_only=True), sheet_name)
    last = last_data_row(formulas)
    if last == 0:
        raise SourceReadError("source_empty")
    width = formulas.max_column
    rows: list[list[Cell]] = []
    for r in range(1, last + 1):
        cells = []
        for c in range(1, width + 1):
            raw = formulas.cell(r, c)
            is_formula = raw.data_type == "f"
            cells.append(Cell(cell_text(values.cell(r, c).value if is_formula else raw.value), is_formula))
        while cells and not cells[-1].value and not cells[-1].formula:
            cells.pop()
        rows.append(cells)
    header = [c.value.strip() for c in rows[0]]
    body = [SheetRow(row_number=i + 2, cells=tuple(cells)) for i, cells in enumerate(rows[1:])]
    has_drawings = bool(getattr(formulas, "_images", None) or getattr(formulas, "_charts", None))
    return SheetTable(header=header, rows=body, meta={"sheet": sheet_name, "has_drawings": has_drawings})


def lock_file(path: Path) -> Path:
    return path.with_name("~$" + path.name)


def is_open_elsewhere(path: Path) -> bool:
    """Excel keeps ~$<name> beside an open workbook and locks the file itself (decision 27-3)."""
    if lock_file(path).exists():
        return True
    try:
        with open(path, "r+b"):
            return False
    except PermissionError:
        return True


def backup(path: Path, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = folder / f"{path.stem}.backup-{stamp}{path.suffix}"
    n = 2
    while target.exists():
        target = folder / f"{path.stem}.backup-{stamp}-{n}{path.suffix}"
        n += 1
    shutil.copy2(path, target)
    return target


def _copy_style(source, target) -> None:  # noqa: ANN001 - openpyxl cells
    if source.has_style:
        target._style = copy(source._style)


def _set_value(cell, value) -> None:  # noqa: ANN001
    cell.value = value
    if isinstance(value, str):
        cell.data_type = "s"  # text stays text even if it starts with "=" (ARCHITECTURE.md 8)


def write(path: Path, sheet_name: str, plan: WritePlan) -> dict[str, int]:
    """Apply the plan. Returns the row number given to each appended line."""
    if path.suffix.lower() in READ_ONLY_SUFFIXES:
        raise SourceReadError("source_read_only")
    if is_open_elsewhere(path):
        raise SourceReadError("source_open_in_excel")
    workbook = _load(path, data_only=False)
    sheet = _sheet(workbook, sheet_name)
    for column, name in plan.new_headers:
        cell = sheet.cell(1, column + 1)
        _set_value(cell, name)
        if column > 0:
            _copy_style(sheet.cell(1, column), cell)
    for write_ in plan.cells:
        _set_value(sheet.cell(write_.row_number, write_.column + 1), write_.value)
    rows: dict[str, int] = {}
    next_row = last_data_row(sheet) + 1
    width = max(sheet.max_column, max((c for c, _ in plan.new_headers), default=0) + 1)
    for append in plan.appended:
        if append.template_row:
            for col in range(1, width + 1):
                _copy_style(sheet.cell(append.template_row, col), sheet.cell(next_row, col))
            height = sheet.row_dimensions[append.template_row].height
            if height:
                sheet.row_dimensions[next_row].height = height
        for column, value in append.values.items():
            _set_value(sheet.cell(next_row, column + 1), value)
        rows[append.line_id] = next_row
        next_row += 1
    temp = path.with_name(f"~gochamazevox-{path.stem}.tmp{path.suffix}")
    try:
        workbook.save(temp)
        os.replace(temp, path)
    except PermissionError as exc:
        raise SourceReadError("source_locked", path=str(path)) from exc
    finally:
        if temp.exists():
            temp.unlink()
    return rows


def create(path: Path, sheet_name: str, header: list[str], rows: list[list[object]]) -> None:
    """Create a new single-sheet Excel (.xlsx) script with formula-safe values (E-3, E-5)."""
    if path.exists() and is_open_elsewhere(path):
        raise SourceReadError("file_locked", path=str(path))
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = sheet_name
    for col, name in enumerate(header, start=1):
        _set_value(sheet.cell(1, col), name)
    for row_index, row in enumerate(rows, start=2):
        for col, value in enumerate(row, start=1):
            if value is not None:
                _set_value(sheet.cell(row_index, col), value)
    temp = path.with_name(f"~gochamazevox-{path.stem}.tmp{path.suffix}")
    try:
        workbook.save(temp)
        os.replace(temp, path)
    except PermissionError as exc:
        raise SourceReadError("file_locked", path=str(path)) from exc
    finally:
        if temp.exists():
            temp.unlink()
