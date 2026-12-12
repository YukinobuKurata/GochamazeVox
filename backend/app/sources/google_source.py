"""Google Sheets: OAuth, reading, writing values, adding rows and moving rows.

Decisions 3-2a (edit access only while write-back is on), 27-2 (values only), 27-5 (move rows
with moveDimension so colors and heights move along), 27-8 (new rows copy the formatting of
the row before them). The OAuth part is ported from 0.8 (google_sheets_service.py).
Secrets live in <data folder>/secrets/google/ and never appear in logs.
"""
from __future__ import annotations

import json
import logging
import re
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlparse

import httpx

from app.sources.csv_source import SourceReadError
from app.sources.plan import WritePlan
from app.sources.table import Cell, SheetRow, SheetTable, cell_text

log = logging.getLogger(__name__)

SCOPE_READ = "https://www.googleapis.com/auth/spreadsheets.readonly"
SCOPE_WRITE = "https://www.googleapis.com/auth/spreadsheets"
API = "https://sheets.googleapis.com/v4/spreadsheets"
_URL_ID = re.compile(r"/spreadsheets/d/([a-zA-Z0-9_-]{10,})")
_RAW_ID = re.compile(r"^[a-zA-Z0-9_-]{15,}$")
_GID = re.compile(r"(?:^|[&#?])gid=(\d+)")
_SECRET = re.compile(r"(ya29\.[\w.-]+|1//[\w.-]+|GOCSPX-[\w-]+|\"(?:access_token|refresh_token|client_secret)\"\s*:\s*\"[^\"]+\")")


def redact(text: str) -> str:
    return _SECRET.sub("[redacted]", text)


def parse_spreadsheet(url_or_id: str) -> tuple[str, int | None]:
    raw = (url_or_id or "").strip()
    if raw.startswith(("http://", "https://")):
        parsed = urlparse(raw)
        match = _URL_ID.search(parsed.path)
        if not match:
            raise SourceReadError("google_url_invalid")
        gid = None
        for part in (parsed.fragment, parsed.query):
            found = _GID.search(part or "")
            if found:
                gid = int(found.group(1))
                break
        if gid is None and parsed.query:
            values = parse_qs(parsed.query).get("gid")
            if values and values[0].isdigit():
                gid = int(values[0])
        return match.group(1), gid
    if _RAW_ID.match(raw):
        return raw, None
    raise SourceReadError("google_url_invalid")


def column_letters(index: int) -> str:
    """0 -> A, 25 -> Z, 26 -> AA."""
    letters = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        letters = chr(65 + rest) + letters
    return letters


def a1(tab: str, row: int, column: int) -> str:
    return f"'{tab.replace(chr(39), chr(39) * 2)}'!{column_letters(column)}{row}"


# --- OAuth ---------------------------------------------------------------------------------------


class GoogleAuth:
    def __init__(self, secrets_dir: Path) -> None:
        self.folder = secrets_dir / "google"
        self._lock = threading.Lock()
        self.status = "idle"  # idle / pending / completed / error
        self.error: str | None = None

    @property
    def client_secret_path(self) -> Path:
        return self.folder / "client_secret.json"

    @property
    def token_path(self) -> Path:
        return self.folder / "token.json"

    def _credentials(self):  # noqa: ANN202 - google.oauth2.credentials.Credentials
        from google.oauth2.credentials import Credentials

        if not self.token_path.is_file():
            return None
        try:
            return Credentials.from_authorized_user_file(str(self.token_path))
        except (ValueError, OSError) as exc:
            log.warning("Could not read the Google token: %s", redact(str(exc)))
            return None

    def info(self) -> dict[str, Any]:
        creds = self._credentials()
        scopes = list(creds.scopes or []) if creds else []
        return {
            "has_client_secret": self.client_secret_path.is_file(),
            "signed_in": bool(creds and (creds.valid or creds.refresh_token)),
            "can_write": SCOPE_WRITE in scopes,
            "sign_in": self.status,
            "error": self.error,
        }

    def save_client_secret(self, source: Path) -> None:
        try:
            data = json.loads(source.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            raise SourceReadError("google_client_secret_invalid") from exc
        section = data.get("installed") or data.get("web") or {}
        if not section.get("client_id") or not section.get("client_secret"):
            raise SourceReadError("google_client_secret_invalid")
        self.folder.mkdir(parents=True, exist_ok=True)
        temp = self.client_secret_path.with_suffix(".tmp")
        temp.write_text(json.dumps(data), encoding="utf-8")
        temp.replace(self.client_secret_path)

    def start_sign_in(self, *, write: bool, timeout_sec: int = 180) -> None:
        """Open the browser for consent. Read-only unless write-back is on (decision 3-2a)."""
        if not self.client_secret_path.is_file():
            raise SourceReadError("google_client_secret_missing")
        with self._lock:
            if self.status == "pending":
                return
            self.status, self.error = "pending", None
        scopes = [SCOPE_WRITE] if write else [SCOPE_READ]

        def run() -> None:
            from google_auth_oauthlib.flow import InstalledAppFlow

            try:
                flow = InstalledAppFlow.from_client_secrets_file(str(self.client_secret_path), scopes=scopes)
                creds = flow.run_local_server(
                    port=0, open_browser=True, timeout_seconds=timeout_sec,
                    success_message="GochamazeVox: Google sign-in finished. You can close this tab.",
                )
                temp = self.token_path.with_suffix(".tmp")
                temp.write_text(creds.to_json(), encoding="utf-8")
                temp.replace(self.token_path)
                with self._lock:
                    self.status = "completed"
            except Exception as exc:  # noqa: BLE001 - reported to the screen
                with self._lock:
                    self.status, self.error = "error", redact(str(exc))

        threading.Thread(target=run, daemon=True, name="google-sign-in").start()

    def sign_out(self) -> None:
        self.token_path.unlink(missing_ok=True)
        self.status, self.error = "idle", None

    def access_token(self, *, write: bool) -> str:
        from google.auth.transport.requests import Request

        creds = self._credentials()
        if creds is None:
            raise SourceReadError("google_not_signed_in")
        if write and SCOPE_WRITE not in (creds.scopes or []):
            raise SourceReadError("google_write_permission_needed")
        if not creds.valid:
            if not (creds.expired and creds.refresh_token):
                raise SourceReadError("google_not_signed_in")
            try:
                creds.refresh(Request())
            except Exception as exc:  # noqa: BLE001
                log.warning("Google token refresh failed: %s", redact(str(exc)))
                raise SourceReadError("google_not_signed_in") from exc
            temp = self.token_path.with_suffix(".tmp")
            temp.write_text(creds.to_json(), encoding="utf-8")
            temp.replace(self.token_path)
        return str(creds.token)


# --- API ---------------------------------------------------------------------------------------


class GoogleSheets:
    def __init__(self, token: Callable[[bool], str], transport: httpx.BaseTransport | None = None) -> None:
        self._token = token
        self._client = httpx.Client(transport=transport, timeout=30.0)

    def _call(self, method: str, url: str, *, write: bool = False, **kwargs: Any) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {self._token(write)}"}
        try:
            response = self._client.request(method, url, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            raise SourceReadError("google_network", detail=redact(str(exc))) from exc
        if response.status_code in (401, 403):
            code = "google_permission_denied" if response.status_code == 403 else "google_not_signed_in"
            raise SourceReadError(code, detail=redact(response.text[:300]))
        if response.status_code == 404:
            raise SourceReadError("google_not_found")
        if response.status_code >= 400:
            raise SourceReadError("google_api_error", status=response.status_code, detail=redact(response.text[:300]))
        return response.json() if response.content else {}

    def metadata(self, spreadsheet_id: str) -> dict[str, Any]:
        fields = ("properties.title,sheets(properties(sheetId,title,index,gridProperties(rowCount,columnCount)),"
                  "merges,protectedRanges(range,unprotectedRanges),basicFilter)")
        return self._call("GET", f"{API}/{spreadsheet_id}", params={"fields": fields})

    def tabs(self, spreadsheet_id: str) -> list[dict[str, Any]]:
        meta = self.metadata(spreadsheet_id)
        return [{"name": s["properties"]["title"], "id": str(s["properties"]["sheetId"])} for s in meta.get("sheets", [])]

    def sheet(self, spreadsheet_id: str, tab: str) -> dict[str, Any]:
        for sheet in self.metadata(spreadsheet_id).get("sheets", []):
            if sheet["properties"]["title"] == tab:
                return sheet
        raise SourceReadError("sheet_not_found", sheet=tab)

    def values(self, spreadsheet_id: str, tab: str, render: str) -> list[list[Any]]:
        quoted = quote(f"'{tab.replace(chr(39), chr(39) * 2)}'", safe="")
        data = self._call("GET", f"{API}/{spreadsheet_id}/values/{quoted}",
                          params={"valueRenderOption": render, "dateTimeRenderOption": "FORMATTED_STRING"})
        return data.get("values", [])

    def hidden_rows(self, spreadsheet_id: str, tab: str) -> list[int]:
        data = self._call("GET", f"{API}/{spreadsheet_id}", params={
            "ranges": f"'{tab}'", "fields": "sheets(data(rowMetadata(hiddenByFilter)))"})
        hidden: list[int] = []
        for sheet in data.get("sheets", []):
            for block in sheet.get("data", []):
                for index, meta in enumerate(block.get("rowMetadata", [])):
                    if meta.get("hiddenByFilter"):
                        hidden.append(index)
        return hidden

    def update_values(self, spreadsheet_id: str, data: list[dict[str, Any]]) -> None:
        # RAW: text is stored as text even when it starts with "=" (ARCHITECTURE.md 8)
        self._call("POST", f"{API}/{spreadsheet_id}/values:batchUpdate", write=True,
                   json={"valueInputOption": "RAW", "data": data})

    def batch_update(self, spreadsheet_id: str, requests: list[dict[str, Any]]) -> None:
        if requests:
            self._call("POST", f"{API}/{spreadsheet_id}:batchUpdate", write=True, json={"requests": requests})

    def create_spreadsheet(self, title: str, sheet_name: str, rows: list[list[Any]]) -> dict[str, Any]:
        """Create a new Google Spreadsheet on the user's Drive and populate it with RAW values (E-3)."""
        col_count = max(26, max((len(r) for r in rows), default=0) + 2)
        row_count = max(1000, len(rows) + 20)
        created = self._call(
            "POST",
            API,
            write=True,
            json={
                "properties": {"title": title},
                "sheets": [{
                    "properties": {
                        "title": sheet_name,
                        "gridProperties": {"rowCount": row_count, "columnCount": col_count},
                    },
                }],
            },
        )
        spreadsheet_id = str(created["spreadsheetId"])
        first_sheet = (created.get("sheets") or [{}])[0].get("properties") or {}
        sheet_id = str(first_sheet.get("sheetId", 0))
        actual_tab = str(first_sheet.get("title") or sheet_name)
        url = str(created.get("spreadsheetUrl") or f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/edit#gid={sheet_id}")
        if rows:
            width = max(len(r) for r in rows)
            end_col = column_letters(max(0, width - 1))
            escaped = actual_tab.replace("'", "''")
            matrix = [[_json_value(v) for v in row] for row in rows]
            self.update_values(spreadsheet_id, [{"range": f"'{escaped}'!A1:{end_col}{len(rows)}", "values": matrix}])
        return {
            "spreadsheet_id": spreadsheet_id,
            "sheet_id": sheet_id,
            "tab_name": actual_tab,
            "title": title,
            "url": url,
        }


def read(api: GoogleSheets, spreadsheet_id: str, tab: str) -> SheetTable:
    raw = api.values(spreadsheet_id, tab, "UNFORMATTED_VALUE")
    shown = api.values(spreadsheet_id, tab, "FORMATTED_VALUE")
    formulas = api.values(spreadsheet_id, tab, "FORMULA")
    if not raw:
        raise SourceReadError("source_empty")

    def at(rows: list[list[Any]], r: int, c: int) -> Any:
        return rows[r][c] if r < len(rows) and c < len(rows[r]) else None

    header = [cell_text(v).strip() for v in raw[0]]
    body = []
    for r in range(1, len(raw)):
        width = max(len(raw[r]), len(shown[r]) if r < len(shown) else 0)
        cells = []
        for c in range(width):
            formula = at(formulas, r, c)
            is_formula = isinstance(formula, str) and formula.startswith("=")
            # Numbers come unformatted ("1158368670", not "1.16E+09"); text as shown.
            value = at(raw, r, c)
            cells.append(Cell(cell_text(value if isinstance(value, int | float) else at(shown, r, c)), is_formula))
        body.append(SheetRow(row_number=r + 1, cells=tuple(cells)))
    return SheetTable(header=header, rows=body, meta={"sheet": tab, "rows_read": len(raw)})


def reorder_blockers(sheet: dict[str, Any], first_row_index: int, hidden: list[int]) -> list[str]:
    """Why rows cannot be moved (decision 27-5): vertical merges, protected ranges, filtered rows."""
    reasons: list[str] = []
    sheet_id = sheet["properties"]["sheetId"]
    for merge in sheet.get("merges", []):
        if merge.get("endRowIndex", 0) - merge.get("startRowIndex", 0) > 1 and merge.get("endRowIndex", 0) > first_row_index:
            reasons.append("vertical_merge")
            break
    for protected in sheet.get("protectedRanges", []):
        area = protected.get("range", {})
        if area.get("sheetId", sheet_id) != sheet_id:
            continue
        if area.get("endRowIndex") is None or area.get("endRowIndex", 0) > first_row_index:
            reasons.append("protected_range")
            break
    if any(i >= first_row_index for i in hidden):
        reasons.append("filtered_rows")
    return reasons


class MoveAfterWriteError(Exception):
    """The values were committed, but the subsequent row move did not complete."""

    def __init__(self, error: SourceReadError):
        super().__init__(error.code)
        self.error = error


def write(api: GoogleSheets, spreadsheet_id: str, tab: str, plan: WritePlan, last_row: int,
          moves: list[tuple[int, int, int]], *, expected_tab_id: str | None) -> dict[str, int]:
    """Values first, then new rows (format copied, then values), then row moves."""
    sheet = api.sheet(spreadsheet_id, tab)
    sheet_id = sheet["properties"]["sheetId"]
    if expected_tab_id is not None and str(sheet_id) != str(expected_tab_id):
        raise SourceReadError("source_changed")
    grid = sheet["properties"].get("gridProperties", {})
    data = [{"range": a1(tab, 1, column), "values": [[name]]} for column, name in plan.new_headers]
    data += [{"range": a1(tab, w.row_number, w.column), "values": [[_json_value(w.value)]]} for w in plan.cells]
    requests: list[dict[str, Any]] = []
    rows: dict[str, int] = {}
    width = max(grid.get("columnCount", 26), max((c for c, _ in plan.new_headers), default=0) + 1)
    if plan.new_headers and max(c for c, _ in plan.new_headers) + 1 > grid.get("columnCount", 26):
        requests.append({"appendDimension": {"sheetId": sheet_id, "dimension": "COLUMNS",
                                             "length": max(c for c, _ in plan.new_headers) + 1 - grid.get("columnCount", 26)}})
    needed = last_row + len(plan.appended) - grid.get("rowCount", 1000)
    if needed > 0:
        requests.append({"appendDimension": {"sheetId": sheet_id, "dimension": "ROWS", "length": needed}})
    for offset, append in enumerate(plan.appended):
        row = last_row + 1 + offset
        rows[append.line_id] = row
        if append.template_row:
            requests.append({"copyPaste": {
                "source": {"sheetId": sheet_id, "startRowIndex": append.template_row - 1, "endRowIndex": append.template_row,
                           "startColumnIndex": 0, "endColumnIndex": width},
                "destination": {"sheetId": sheet_id, "startRowIndex": row - 1, "endRowIndex": row,
                                "startColumnIndex": 0, "endColumnIndex": width},
                "pasteType": "PASTE_FORMAT"}})
        data += [{"range": a1(tab, row, column), "values": [[_json_value(value)]]} for column, value in append.values.items()]
    api.batch_update(spreadsheet_id, requests)  # make room and copy formats before writing values
    if data:
        try:
            api.update_values(spreadsheet_id, data)
        except SourceReadError as exc:
            if exc.code == "google_network" or exc.params.get("status", 0) >= 500:
                raise SourceReadError("writeback_uncertain", reason=exc.code) from exc
            raise
    try:
        api.batch_update(spreadsheet_id, [
            {"moveDimension": {"source": {"sheetId": sheet_id, "dimension": "ROWS", "startIndex": s, "endIndex": e},
                               "destinationIndex": d}} for s, e, d in moves])
    except SourceReadError as exc:
        if data:
            raise MoveAfterWriteError(exc) from exc
        if exc.code == "google_network" or exc.params.get("status", 0) >= 500:
            raise SourceReadError("writeback_uncertain", reason=exc.code) from exc
        raise
    return rows


def _json_value(value: Any) -> Any:
    return "" if value is None else value
