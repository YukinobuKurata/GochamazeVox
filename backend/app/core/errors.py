"""Error codes. The backend returns a code and values; the screen builds the wording (decision 15-2)."""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

# Codes used by the API. Add new ones here so the screen's translation files can be checked against it.
ERROR_CODES = (
    "validation_error",
    "not_found",
    "forbidden_host",
    "forbidden_origin",
    "unsupported_setting",
    "db_too_new",
    "source_locked",
    "writeback_partial",
    "writeback_uncertain",
    "file_locked",
    "internal_error",
    "dictionary_invalid",
    "dictionary_duplicate",
    "archive_invalid",
    "archive_too_new",
    "backup_directory_inside_data",
    "backup_failed",
    "backup_running",
    "backup_restore_pending",
    "backup_changed",
    "undo_conflict",
)


class AppError(Exception):
    def __init__(self, code: str, *, status: int = 400, params: dict[str, Any] | None = None):
        super().__init__(code)
        self.code = code
        self.status = status
        self.params = params or {}


def error_body(code: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"error": {"code": code, "params": params or {}}}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(error_body(exc.code, exc.params), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields = [".".join(str(p) for p in e.get("loc", ()) if p != "body") for e in exc.errors()]
        return JSONResponse(error_body("validation_error", {"fields": fields}), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = "not_found" if exc.status_code == 404 else "internal_error"
        return JSONResponse(error_body(code), status_code=exc.status_code)

    @app.exception_handler(PermissionError)
    async def _permission(_: Request, exc: PermissionError) -> JSONResponse:
        params = {"path": str(exc.filename)} if exc.filename else {}
        return JSONResponse(error_body("file_locked", params), status_code=409)
