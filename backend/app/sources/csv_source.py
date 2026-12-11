"""CSV source: read with the detected encoding and newline, write back the whole file the same way."""
from __future__ import annotations

import csv
import io
import os
from pathlib import Path
from typing import Any

from app.sources.table import Cell, SheetRow, SheetTable

ENCODINGS = ("utf-8-sig", "utf-8", "cp932")  # BOM UTF-8, UTF-8, Shift_JIS (decision 3-2d (7))


class SourceReadError(Exception):
    def __init__(self, code: str, **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.params = params


def _decode(raw: bytes) -> tuple[str, str]:
    for encoding in ENCODINGS:
        if encoding == "utf-8" and raw.startswith(b"\xef\xbb\xbf"):
            continue
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError:
            continue
        if encoding == "utf-8-sig" and not raw.startswith(b"\xef\xbb\xbf"):
            continue
        return text, encoding
    raise SourceReadError("csv_encoding_unknown")


def _newline(text: str) -> str:
    if "\r\n" in text:
        return "\r\n"
    if "\r" in text:
        return "\r"
    return "\n"


def read_raw(path: Path) -> tuple[list[list[str]], str, str]:
    try:
        raw = path.read_bytes()
    except PermissionError as exc:
        raise SourceReadError("source_locked", path=str(path)) from exc
    text, encoding = _decode(raw)
    newline = _newline(text)
    rows = list(csv.reader(io.StringIO(text, newline="")))
    return rows, encoding, newline


def parse_delimited(text: str, delimiter: str = ",") -> SheetTable | None:
    """Parse delimited text (CSV or TSV) into a SheetTable using the same cell rules as CSV import."""
    clean = text.lstrip("\ufeff")
    rows = list(csv.reader(io.StringIO(clean, newline=""), delimiter=delimiter))
    start = next((i for i, r in enumerate(rows) if any(v.strip() for v in r)), None)
    if start is None:
        return None
    header = [h.strip() for h in rows[start]]
    body = [
        SheetRow(
            row_number=i + 2,
            cells=tuple(Cell(v.replace("\r\n", "\n").replace("\r", "\n")) for v in row),
        )
        for i, row in enumerate(rows[start + 1 :])
    ]
    return SheetTable(header=header, rows=body, meta={"delimiter": delimiter})


def read(path: Path) -> SheetTable:
    rows, encoding, newline = read_raw(path)
    if not rows:
        raise SourceReadError("source_empty")
    header = [h.strip() for h in rows[0]]
    body = [
        SheetRow(row_number=i + 2, cells=tuple(Cell(v.replace("\r\n", "\n")) for v in row))
        for i, row in enumerate(rows[1:])
    ]
    return SheetTable(header=header, rows=body, meta={"encoding": encoding, "newline": newline})


def next_backup_path(folder: Path, original: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    n = 1
    while True:
        candidate = folder / f"{original.stem}.v{n:03d}{original.suffix}"
        if not candidate.exists():
            return candidate
        n += 1


def write(path: Path, rows: list[list[str]], encoding: str, newline: str, *, lock_code: str = "source_locked") -> None:
    """Write the whole file through a temporary file in the same folder."""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator=newline)
    for row in rows:
        writer.writerow(row)
    temp = path.with_name(path.name + ".gochamazevox-tmp")
    try:
        temp.write_bytes(buffer.getvalue().encode(encoding))
        os.replace(temp, path)
    except PermissionError as exc:
        raise SourceReadError(lock_code, path=str(path)) from exc
    finally:
        temp.unlink(missing_ok=True)


def create(path: Path, rows: list[list[str]]) -> None:
    """Write a new UTF-8 (with BOM) CSV script so Excel opens Japanese text cleanly (E-3)."""
    write(path, rows, encoding="utf-8-sig", newline="\r\n", lock_code="file_locked")
