"""Calc (.ods): read only (decision 27-4). Parses content.xml with the standard library."""
from __future__ import annotations

import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from app.sources.csv_source import SourceReadError
from app.sources.table import Cell, SheetRow, SheetTable, cell_text

NS = {
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
}
_T = "{" + NS["table"] + "}"
_O = "{" + NS["office"] + "}"
_X = "{" + NS["text"] + "}"
MAX_REPEAT = 10_000  # trailing empty rows/columns are stored as huge repeat counts


def _content(path: Path) -> ET.Element:
    try:
        with zipfile.ZipFile(path) as archive:
            return ET.fromstring(archive.read("content.xml"))
    except PermissionError as exc:
        raise SourceReadError("source_locked", path=str(path)) from exc
    except (zipfile.BadZipFile, KeyError, ET.ParseError) as exc:
        raise SourceReadError("source_unreadable", detail=str(exc)) from exc


def sheet_names(path: Path) -> list[str]:
    return [t.get(_T + "name", "") for t in _content(path).iter(_T + "table")]


def _paragraph_text(element: ET.Element) -> str:
    parts: list[str] = []
    if element.text:
        parts.append(element.text)
    for child in element:
        if child.tag == _X + "s":
            parts.append(" " * int(child.get(_X + "c", "1")))
        elif child.tag == _X + "tab":
            parts.append("\t")
        elif child.tag == _X + "line-break":
            parts.append("\n")
        else:
            parts.append(_paragraph_text(child))
        if child.tail:
            parts.append(child.tail)
    return "".join(parts)


def _cell(element: ET.Element) -> Cell:
    kind = element.get(_O + "value-type")
    formula = element.get(_T + "formula") is not None
    if kind in ("float", "percentage", "currency"):
        value = cell_text(float(element.get(_O + "value", "0")))
    elif kind == "boolean":
        value = "TRUE" if element.get(_O + "boolean-value") == "true" else "FALSE"
    else:
        value = "\n".join(_paragraph_text(p) for p in element.findall("text:p", NS))
    return Cell(value, formula)


def read(path: Path, sheet: str) -> SheetTable:
    root = _content(path)
    table = next((t for t in root.iter(_T + "table") if t.get(_T + "name") == sheet), None)
    if table is None:
        raise SourceReadError("sheet_not_found", sheet=sheet)
    rows: list[list[Cell]] = []
    for row in table.iter(_T + "table-row"):
        cells: list[Cell] = []
        for cell in row:
            if cell.tag not in (_T + "table-cell", _T + "covered-table-cell"):
                continue
            repeat = min(int(cell.get(_T + "number-columns-repeated", "1")), MAX_REPEAT)
            cells.extend([_cell(cell)] * repeat)
        while cells and not cells[-1].value:
            cells.pop()
        repeat = min(int(row.get(_T + "number-rows-repeated", "1")), MAX_REPEAT)
        rows.extend([cells] * repeat)
    while rows and not rows[-1]:
        rows.pop()
    if not rows:
        raise SourceReadError("source_empty")
    header = [c.value.strip() for c in rows[0]]
    body = [SheetRow(row_number=i + 2, cells=tuple(r)) for i, r in enumerate(rows[1:])]
    return SheetTable(header=header, rows=body, meta={"sheet": sheet})
