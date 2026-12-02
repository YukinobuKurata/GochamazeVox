"""Google Sheets read-only integration routes."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from app.api.deps import call_open_native_picker, studio_ctx
from app.api.schemas import (
    GoogleSheetsCredentialsRequest,
    GoogleSheetsFetchRequest,
    GoogleSheetsInspectRequest,
)
from app.core.i18n import bi

router = APIRouter()


@router.get("/integrations/google-sheets/status")
def google_sheets_status(request: Request) -> dict[str, Any]:
    return studio_ctx(request).google_sheets.get_status()


@router.post("/integrations/google-sheets/credentials")
def google_sheets_credentials(
    request: Request, body: GoogleSheetsCredentialsRequest
) -> dict[str, Any]:
    st = studio_ctx(request)
    file_path = body.file_path
    if body.use_native_dialog or not file_path:
        try:
            res = call_open_native_picker(
                kind="open_json",
                title=bi(
                    "Google OAuth クライアント JSON (client_secret.json) を選択",
                    "Select Google OAuth Client JSON (client_secret.json)",
                ),
                initial_dir=str(st.google_sheets.oauth_dir)
                if st.google_sheets.oauth_dir.is_dir()
                else str(Path.home() / "Downloads"),
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        picked = list(res.get("paths") or [])
        if res.get("cancelled") or not picked:
            return {"cancelled": True, "status": st.google_sheets.get_status()}
        file_path = picked[0]
    try:
        status = st.google_sheets.save_client_secret_from_path(file_path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"cancelled": False, "status": status}


@router.post("/integrations/google-sheets/auth-start")
def google_sheets_auth_start(request: Request) -> dict[str, Any]:
    try:
        return studio_ctx(request).google_sheets.start_oauth_flow()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/integrations/google-sheets/disconnect")
def google_sheets_disconnect(request: Request) -> dict[str, Any]:
    return studio_ctx(request).google_sheets.disconnect()


@router.post("/integrations/google-sheets/inspect")
def google_sheets_inspect(
    request: Request, body: GoogleSheetsInspectRequest
) -> dict[str, Any]:
    try:
        return studio_ctx(request).google_sheets.inspect_spreadsheet(body.url_or_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/integrations/google-sheets/fetch")
def google_sheets_fetch(request: Request, body: GoogleSheetsFetchRequest) -> dict[str, Any]:
    st = studio_ctx(request)
    try:
        result = st.google_sheets.fetch_sheet_rows(
            body.url_or_id,
            sheet_name=body.sheet_name,
            cell_range=body.cell_range,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    if body.project_id and st.repo.get_project(body.project_id):
        st.repo.record_import_source(
            body.project_id,
            {
                "source_type": "google_sheets",
                "source_identifier": result["spreadsheet_id"],
                "sheet_name": result["sheet_name"],
                "sheet_gid": result["sheet_gid"],
                "cell_range": result["cell_range"],
                "metadata": {"title": result["title"]},
            },
        )
    return result
