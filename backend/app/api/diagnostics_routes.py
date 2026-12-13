"""診断と整理 (docs/STAGE6.md CO-1). Not offered to MCP (decision 14-3 keeps cleanup with the user)."""
from __future__ import annotations

import os
import subprocess
from typing import Any

from fastapi import APIRouter, Body, Depends, Query
from pydantic import BaseModel

from app.api.deps import Container, get_container
from app.core.errors import AppError
from app.services.diagnostics_service import USAGE_FOLDERS, ConvertMp3Request, DiagnosticsService

router = APIRouter(prefix="/api/v1/diagnostics")


def _service(c: Container) -> DiagnosticsService:
    return DiagnosticsService(c.db, c.paths, c.settings, c.generation)


@router.get("/usage")
def usage(c: Container = Depends(get_container)) -> dict[str, Any]:
    return _service(c).usage()


@router.get("/integrity")
def integrity(c: Container = Depends(get_container)) -> dict[str, Any]:
    return _service(c).integrity()


@router.post("/cache/clear")
def clear_cache(c: Container = Depends(get_container)) -> dict[str, Any]:
    return _service(c).clear_cache()


@router.get("/log")
def log(lines: int = Query(200, ge=1, le=2000), c: Container = Depends(get_container)) -> dict[str, Any]:
    return _service(c).log_tail(lines)


@router.post("/report")
def report(c: Container = Depends(get_container)) -> dict[str, Any]:
    return _service(c).report()


@router.post("/convert-mp3/preview")
def preview_convert_mp3(
    body: ConvertMp3Request = Body(default_factory=ConvertMp3Request),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    return _service(c).preview_convert_mp3(body)


@router.post("/convert-mp3")
def convert_mp3(
    body: ConvertMp3Request = Body(default_factory=ConvertMp3Request),
    c: Container = Depends(get_container),
) -> dict[str, Any]:
    return _service(c).convert_mp3(body)


class FolderName(BaseModel):
    name: str


@router.post("/open-folder", include_in_schema=False)
def open_folder(body: FolderName, c: Container = Depends(get_container)) -> dict[str, Any]:
    """Open one of the data folders listed in 「フォルダの使用量」 (Q-12 R-15). Only those names."""
    if body.name not in USAGE_FOLDERS:
        raise AppError("not_found", status=404, params={"what": "folder"})
    folder = c.paths.data_dir / body.name
    if not folder.is_dir():
        raise AppError("not_found", status=404, params={"what": "folder"})
    if os.name != "nt":
        raise AppError("unsupported_platform", status=501)
    subprocess.Popen(["explorer.exe", str(folder)], shell=False)  # noqa: S603, S607 - fixed program, argument list
    return {"path": str(folder)}


@router.post("/open-logs", include_in_schema=False)
def open_logs(c: Container = Depends(get_container)) -> dict[str, Any]:
    folder = c.paths.logs_dir
    folder.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        raise AppError("unsupported_platform", status=501)
    subprocess.Popen(["explorer.exe", str(folder)], shell=False)  # noqa: S603, S607 - fixed program, argument list
    return {"path": str(folder)}

