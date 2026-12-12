"""Lines, takes and projects for the work screen (docs/ARCHITECTURE.md chapter 6)."""
from __future__ import annotations

import os
import re
import subprocess
import webbrowser
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import Container, get_container
from app.core.errors import AppError
from app.core.security import is_within
from app.db.database import utc_now_iso

router = APIRouter(prefix="/api/v1")
_GOOGLE_SHEET_ID = re.compile(r"^[a-zA-Z0-9_-]{10,}$")


def _open_folder_in_explorer(path: Path) -> None:
    if os.name != "nt":
        raise AppError("unsupported_platform", status=501)
    subprocess.Popen(["explorer.exe", str(path)], shell=False)  # noqa: S603, S607 - fixed program, argument list


def _reveal_file_in_explorer(path: Path) -> None:
    import ctypes

    if os.name != "nt":
        raise AppError("unsupported_platform", status=501)

    # OleDLL raises OSError on a failed HRESULT. Use WinDLL for the void functions.
    ole = ctypes.OleDLL("ole32")
    memory = ctypes.WinDLL("ole32")
    shell = ctypes.OleDLL("shell32")
    ole.CoInitializeEx.argtypes = (ctypes.c_void_p, ctypes.c_ulong)
    memory.CoUninitialize.argtypes = ()
    memory.CoUninitialize.restype = None
    memory.CoTaskMemFree.argtypes = (ctypes.c_void_p,)
    memory.CoTaskMemFree.restype = None
    shell.SHParseDisplayName.argtypes = (
        ctypes.c_wchar_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p), ctypes.c_ulong, ctypes.c_void_p,
    )
    shell.SHOpenFolderAndSelectItems.argtypes = (ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_ulong)

    item = ctypes.c_void_p()
    ole.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED
    try:
        shell.SHParseDisplayName(str(path), None, ctypes.byref(item), 0, None)
        # With no child array, the absolute item ID opens its parent and selects the item.
        shell.SHOpenFolderAndSelectItems(item, 0, None, 0)
    finally:
        if item:
            memory.CoTaskMemFree(item)
        memory.CoUninitialize()


def _open_external_url(url: str) -> None:
    if os.name == "nt":
        os.startfile(url)  # noqa: S606 - validated https:// URL only
    else:
        webbrowser.open(url)


def _validate_https_url(raw: str) -> str:
    url = raw.strip()
    if not url or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in url):
        raise AppError("validation_error", status=422, params={"fields": ["url"]})
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.netloc or not parsed.hostname:
        raise AppError("validation_error", status=422, params={"fields": ["url"]})
    return url


class ProjectPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)


@router.patch("/projects/{project_id}")
def patch_project(project_id: str, body: ProjectPatch, c: Container = Depends(get_container)) -> dict[str, Any]:
    changes = body.model_dump(exclude_none=True)
    if changes:
        sets = ", ".join(f"{k} = ?" for k in changes)
        with c.db.transaction() as conn:
            if not conn.execute(f"UPDATE projects SET {sets}, updated_at = ? WHERE id = ? AND deleted_at IS NULL",
                                (*(v.strip() if k == "name" else v for k, v in changes.items()), utc_now_iso(), project_id)).rowcount:
                raise AppError("not_found", status=404, params={"what": "project"})
    return {"id": project_id}


@router.post("/projects/{project_id}/open")
def open_project(project_id: str, c: Container = Depends(get_container)) -> dict[str, Any]:
    with c.db.transaction() as conn:
        conn.execute("UPDATE projects SET last_opened_at = ? WHERE id = ? AND deleted_at IS NULL", (utc_now_iso(), project_id))
    return {"id": project_id}


@router.delete("/projects/{project_id}")
def delete_project(project_id: str, c: Container = Depends(get_container)) -> dict[str, Any]:
    """Only the record is hidden; the takes stay on disk (decision B04)."""
    with c.db.transaction() as conn:
        if not conn.execute("UPDATE projects SET deleted_at = ? WHERE id = ? AND deleted_at IS NULL", (utc_now_iso(), project_id)).rowcount:
            raise AppError("not_found", status=404, params={"what": "project"})
        conn.execute("UPDATE generation_jobs SET status = 'canceled', finished_at = ? WHERE project_id = ? AND status IN ('queued', 'paused')",
                     (utc_now_iso(), project_id))
    return {"id": project_id}


@router.post("/projects/{project_id}/restore")
def restore_project(project_id: str, c: Container = Depends(get_container)) -> dict[str, Any]:
    """Undo hiding a project from the list (P-13)."""
    with c.db.transaction() as conn:
        row = conn.execute("SELECT deleted_at FROM projects WHERE id = ?", (project_id,)).fetchone()
        if row is None:
            raise AppError("not_found", status=404, params={"what": "project"})
        if row["deleted_at"] is not None:
            conn.execute("UPDATE projects SET deleted_at = NULL, updated_at = ? WHERE id = ?", (utc_now_iso(), project_id))
    return {"id": project_id}


@router.post("/projects/{project_id}/open-folder")
def open_project_folder(project_id: str, c: Container = Depends(get_container)) -> dict[str, Any]:
    """Open the project's own audio folder recorded in the DB; never accepts a caller path (P-10)."""
    with c.db.readonly() as conn:
        row = conn.execute("SELECT folder_name FROM projects WHERE id = ? AND deleted_at IS NULL", (project_id,)).fetchone()
    if row is None:
        raise AppError("not_found", status=404, params={"what": "project"})
    path = (c.paths.projects_dir / row["folder_name"]).resolve()
    if not is_within(path, c.paths.projects_dir) or not path.is_dir():
        raise AppError("project_folder_not_found", status=404)
    _open_folder_in_explorer(path)
    return {"id": project_id}


@router.post("/projects/{project_id}/source/reveal")
def reveal_project_source(project_id: str, c: Container = Depends(get_container)) -> dict[str, Any]:
    """Reveal the connected source script recorded in the DB: Explorer for files, default browser for Google Sheets (P-10)."""
    with c.db.readonly() as conn:
        if conn.execute("SELECT 1 FROM projects WHERE id = ? AND deleted_at IS NULL", (project_id,)).fetchone() is None:
            raise AppError("not_found", status=404, params={"what": "project"})
        source = conn.execute("SELECT kind, locator, tab_id FROM sources WHERE project_id = ?", (project_id,)).fetchone()
    if source is None:
        raise AppError("source_not_connected", status=404)
    if source["kind"] == "google":
        sheet_id = str(source["locator"]).strip()
        if not _GOOGLE_SHEET_ID.fullmatch(sheet_id):
            raise AppError("google_url_invalid", status=400)
        url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit"
        tab_id = source["tab_id"]
        if tab_id is not None and str(tab_id).strip().isdigit():
            url = f"{url}#gid={str(tab_id).strip()}"
        _open_external_url(url)
        return {"id": project_id, "kind": "google", "url": url}
    path = Path(source["locator"])
    if not path.is_absolute() or not path.is_file():
        raise AppError("source_not_found", status=404)
    _reveal_file_in_explorer(path)
    return {"id": project_id, "kind": source["kind"]}


@router.get("/projects/{project_id}/lines")
def list_lines(project_id: str, c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.lines.list(project_id)


class LineAdd(BaseModel):
    model_config = ConfigDict(extra="forbid")
    after_id: str | None = None
    speaker: str | None = None
    text: str | None = None


@router.post("/projects/{project_id}/lines")
def add_line(project_id: str, body: LineAdd, c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.lines.add(project_id, after_id=body.after_id, **body.model_dump(exclude={"after_id"}, exclude_none=True))


class Paste(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=400_000)
    after_id: str | None = None
    renumber_duplicates: bool = False


class PastePreview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(default="", max_length=400_000)
    renumber_duplicates: bool = False


@router.post("/projects/{project_id}/lines/paste/preview")
def paste_lines_preview(project_id: str, body: PastePreview, c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.lines.paste_preview(project_id, body.text, renumber_duplicates=body.renumber_duplicates)


@router.post("/projects/{project_id}/lines/paste")
def paste_lines(project_id: str, body: Paste, c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.lines.paste(project_id, body.text, after_id=body.after_id, renumber_duplicates=body.renumber_duplicates)


class Reorder(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line_id: str
    after_id: str | None = None


@router.post("/projects/{project_id}/lines/reorder")
def reorder_line(project_id: str, body: Reorder, c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.lines.reorder(project_id, body.line_id, body.after_id)


class Bulk(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line_ids: list[str] = Field(min_length=1, max_length=5000)
    action: Literal["generate_on", "generate_off", "set", "ack_stale"]
    values: dict[str, Any] | None = None


@router.post("/projects/{project_id}/lines/bulk")
def bulk_lines(project_id: str, body: Bulk, c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.lines.bulk(project_id, body.line_ids, body.action, body.values)


@router.patch("/lines/{line_id}")
def patch_line(line_id: str, body: dict[str, Any], c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.lines.patch(line_id, body)


class DuplicateLines(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line_ids: list[str] = Field(min_length=1, max_length=5000)


@router.post("/projects/{project_id}/lines/duplicate")
def duplicate_lines(project_id: str, body: DuplicateLines, c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.lines.duplicate_many(project_id, body.line_ids)


@router.post("/lines/{line_id}/duplicate")
def duplicate_line(line_id: str, c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.lines.duplicate(line_id)


@router.delete("/lines/{line_id}")
def delete_line(line_id: str, c: Container = Depends(get_container)) -> dict[str, Any]:
    c.lines.delete(line_id)
    return {"id": line_id}


@router.post("/lines/{line_id}/restore")
def restore_line(line_id: str, c: Container = Depends(get_container)) -> dict[str, Any]:
    c.lines.restore(line_id)
    return {"id": line_id}


@router.get("/lines/{line_id}/send-preview")
def send_preview(line_id: str, c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.lines.send_preview(line_id)


@router.get("/lines/{line_id}/takes")
def line_takes(line_id: str, c: Container = Depends(get_container)) -> list[dict[str, Any]]:
    return c.lines.takes(line_id)


class Adopt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    take_id: str | None


@router.post("/lines/{line_id}/adopt")
def adopt(line_id: str, body: Adopt, c: Container = Depends(get_container)) -> dict[str, Any]:
    c.lines.adopt(line_id, body.take_id)
    return {"id": line_id}


@router.post("/lines/{line_id}/takes/delete-rejected")
def delete_rejected(line_id: str, c: Container = Depends(get_container)) -> dict[str, Any]:
    return c.lines.delete_rejected(line_id)


@router.patch("/takes/{take_id}")
def patch_take(take_id: str, body: dict[str, Any], c: Container = Depends(get_container)) -> dict[str, Any]:
    c.lines.patch_take(take_id, body)
    return {"id": take_id}


@router.post("/takes/{take_id}/open-folder")
def open_take_folder(take_id: str, c: Container = Depends(get_container)) -> dict[str, Any]:
    c.lines.open_take_folder(take_id)
    return {"id": take_id}


class ChooseFile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["file", "folder", "save"] = "file"
    filter: Literal["script", "json", "csv", "xlsx", "any"] = "any"
    default_name: str = Field(default="", max_length=200)
    start: str = Field(default="", max_length=1000)  # where the chooser opens; a file opens its folder


@router.post("/files/choose")
def choose_file(body: ChooseFile, c: Container = Depends(get_container)) -> dict[str, Any]:
    """Opens the Windows chooser on this PC and returns the full path (or null when cancelled)."""
    from app.services import native_dialog

    try:
        return {"path": native_dialog.choose(
            body.kind, body.filter, default_name=body.default_name, start=body.start, lang=c.settings.get_all()["language"]
        )}
    except OSError as exc:
        raise AppError("unsupported_platform", status=501) from exc


class Reveal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(min_length=1, max_length=2000)


@router.post("/system/reveal")
def reveal(body: Reveal) -> dict[str, Any]:
    """Show in Explorer a file or folder this app has just written (Q-12 R-8, R-13); nothing else."""
    from app.services import outputs

    return {"path": str(outputs.reveal(body.path))}


class OpenUrl(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=1, max_length=2000)


@router.post("/system/open-url")
def open_url(body: OpenUrl) -> dict[str, Any]:
    """Open an https:// link in the OS default browser rather than inside the app window (P-14)."""
    url = _validate_https_url(body.url)
    try:
        _open_external_url(url)
    except OSError as exc:
        raise AppError("internal_error", status=500) from exc
    return {"opened": True}


class AppWindowSize(BaseModel):
    model_config = ConfigDict(extra="forbid")
    width: int = Field(ge=480, le=20000)
    height: int = Field(ge=360, le=20000)
    maximized: bool = False


@router.put("/system/app-window")
def save_app_window(body: AppWindowSize, c: Container = Depends(get_container)) -> dict[str, Any]:
    """Remember the app window's size; start.ps1 applies it at the next launch (P-12)."""
    import json

    folder = c.paths.data_dir / "config"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "app_window.json"
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(body.model_dump()), encoding="utf-8")
    temp.replace(target)
    return {"saved": True}
