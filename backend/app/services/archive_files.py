"""ZIP member validation and publication shared by the two backup formats."""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from app.core.errors import AppError
from app.core.security import is_safe_name, is_within
from app.db.database import dumps_json

_RESERVED = re.compile(r"(?:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9¹²³])", re.I)


def member_path(name: str) -> tuple[str, ...]:
    parts = tuple(name.split("/"))
    if any(not is_safe_name(part) or _RESERVED.fullmatch(part.split(".", 1)[0].rstrip()) for part in parts):
        raise ValueError("unsafe ZIP path")
    return parts


def zip_members(zipped: ZipFile) -> dict[str, ZipInfo]:
    members = {}
    paths: dict[str, tuple[str, bool]] = {}
    for item in zipped.infolist():
        parts = member_path(item.filename.removesuffix("/"))
        if item.orig_filename != item.filename or (
            stat.S_IFMT(item.external_attr >> 16) not in (0, stat.S_IFREG, stat.S_IFDIR)
        ):
            raise ValueError("unsupported ZIP member")
        for length in range(1, len(parts) + 1):
            name = "/".join(parts[:length])
            file = length == len(parts) and not item.is_dir()
            prior = paths.setdefault(name.casefold(), (name, file))
            if prior != (name, file) or (file and name in members):
                raise ValueError("conflicting ZIP members")
        if not item.is_dir():
            members[item.filename] = item
    return members


def extract_member(zipped: ZipFile, item: ZipInfo, root: Path) -> None:
    target = root.joinpath(*member_path(item.filename))
    if not is_within(target, root):
        raise ValueError("ZIP member escapes destination")
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipped.open(item) as source, target.open("xb") as dest:
        shutil.copyfileobj(source, dest)


def read_manifest(zipped: ZipFile, name: str) -> dict[str, Any]:
    item = zipped.getinfo(name)
    if item.is_dir() or item.file_size > 64 * 1024 * 1024:
        raise ValueError("invalid ZIP manifest")
    result = json.loads(zipped.read(item))
    if not isinstance(result, dict) or type(result.get("format")) is not int:
        raise ValueError("invalid ZIP manifest")
    if result["format"] > 1:
        raise AppError("archive_too_new", status=422)
    if result["format"] != 1:
        raise ValueError("invalid ZIP format")
    return result


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def unused_zip(destination: Path, stem: str) -> Path:
    suffix = timestamp()
    candidate = destination / f"{stem}_{suffix}.zip"
    serial = 2
    while candidate.exists():
        candidate = destination / f"{stem}-{serial}_{suffix}.zip"
        serial += 1
    return candidate


@contextmanager
def temporary_file(directory: Path) -> Iterator[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=directory, suffix=".partial", delete=False) as stream:
        path = Path(stream.name)
    try:
        yield path
    finally:
        path.unlink(missing_ok=True)


@contextmanager
def new_zip(destination: Path, stem: str) -> Iterator[tuple[Path, ZipFile]]:
    with temporary_file(destination) as temp:
        final = unused_zip(destination, stem)
        with ZipFile(temp, "w", compression=ZIP_DEFLATED, compresslevel=1) as zipped:
            yield final, zipped
        # Windows rename fails if the destination exists. On POSIX link publishes with the same guarantee.
        if os.name == "nt":
            temp.rename(final)
        else:
            os.link(temp, final)


def write_json(path: Path, value: Any) -> None:
    with temporary_file(path.parent) as temp:
        with temp.open("w", encoding="utf-8") as stream:
            stream.write(dumps_json(value))
            stream.flush()
            os.fsync(stream.fileno())
        temp.replace(path)
