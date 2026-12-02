"""Read-only Google Sheets OAuth2 integration service.

Security boundaries:
- Strictly requests `https://www.googleapis.com/auth/spreadsheets.readonly` only.
- Never implements or calls any write/update Google Sheets endpoints.
- Stores `client_secret.json` and `token.json` ONLY under `user-data/config/google_oauth/`
  (outside Git, excluded from normal settings export, redacted in logs).
"""
from __future__ import annotations

import json
import logging
import re
import threading
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlparse

import httpx
from google.auth.transport.requests import Request as GoogleAuthRequest
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

from app.core.config import AppPaths
from app.core.i18n import bi
from app.core.security import redact_secrets

logger = logging.getLogger("app.google_sheets")

READONLY_SCOPES = ["https://www.googleapis.com/auth/spreadsheets.readonly"]
SHEETS_API_BASE = "https://sheets.googleapis.com/v4/spreadsheets"

SPREADSHEET_URL_ID_RE = re.compile(r"/spreadsheets/d/([a-zA-Z0-9_-]{10,})")
RAW_SPREADSHEET_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{15,}$")
GID_RE = re.compile(r"(?:^|[&#?])gid=(\d+)")


def parse_spreadsheet_url(url_or_id: str) -> tuple[str, int | None]:
    """Extract (spreadsheet_id, gid_or_none) from a Google Sheets URL or raw ID."""
    raw = str(url_or_id or "").strip()
    if not raw:
        raise ValueError("Google スプレッドシートの URL またはスプレッドシート ID を入力してください。")

    gid: int | None = None
    if raw.startswith("http://") or raw.startswith("https://"):
        parsed = urlparse(raw)
        m = SPREADSHEET_URL_ID_RE.search(parsed.path)
        if not m:
            raise ValueError("有効な Google スプレッドシートの URL ではありません。")
        spreadsheet_id = m.group(1)

        # Check fragment (#gid=...) first, then query (?gid=...)
        if parsed.fragment:
            gm = GID_RE.search(parsed.fragment)
            if gm:
                gid = int(gm.group(1))
        if gid is None and parsed.query:
            qs = parse_qs(parsed.query)
            if "gid" in qs and qs["gid"] and qs["gid"][0].isdigit():
                gid = int(qs["gid"][0])
        return spreadsheet_id, gid

    if RAW_SPREADSHEET_ID_RE.match(raw):
        return raw, None

    raise ValueError("スプレッドシートの URL または ID の形式が正しくありません。")


def _quote_sheet_title(sheet_name: str) -> str:
    escaped = sheet_name.replace("'", "''")
    return f"'{escaped}'"


class GoogleSheetsService:
    """Manages local OAuth2 Desktop credentials and read-only Sheets API GET calls."""

    def __init__(self, paths: AppPaths) -> None:
        self.paths = paths
        self._lock = threading.Lock()
        self._auth_status: str = "idle"  # idle | pending | completed | error
        self._auth_error: str | None = None
        self._auth_thread: threading.Thread | None = None

    @property
    def oauth_dir(self) -> Path:
        return (self.paths.config_dir / "google_oauth").resolve()

    @property
    def client_secret_path(self) -> Path:
        return self.oauth_dir / "client_secret.json"

    @property
    def token_path(self) -> Path:
        return self.oauth_dir / "token.json"

    def _load_credentials(self) -> Credentials | None:
        if not self.token_path.is_file():
            return None
        try:
            creds = Credentials.from_authorized_user_file(
                str(self.token_path), scopes=READONLY_SCOPES
            )
            return creds
        except Exception as exc:
            logger.warning("Failed to load Google OAuth token: %s", redact_secrets(str(exc)))
            return None

    def get_status(self) -> dict[str, Any]:
        has_client_secret = self.client_secret_path.is_file()
        client_type: str | None = None
        if has_client_secret:
            try:
                data = json.loads(self.client_secret_path.read_text(encoding="utf-8-sig"))
                if isinstance(data, dict):
                    if "installed" in data:
                        client_type = "Desktop (installed)"
                    elif "web" in data:
                        client_type = "Web"
            except Exception:
                client_type = "invalid"

        creds = self._load_credentials()
        connected = bool(creds and (creds.valid or creds.refresh_token))
        token_expiry = creds.expiry.isoformat() if (creds and creds.expiry) else None
        scopes = list(creds.scopes or READONLY_SCOPES) if creds else []

        with self._lock:
            flow_status = self._auth_status
            flow_error = self._auth_error

        return {
            "oauth_dir": str(self.oauth_dir),
            "has_client_secret": has_client_secret,
            "client_type": client_type,
            "connected": connected,
            "token_expiry": token_expiry,
            "scopes": scopes,
            "readonly_only": True,
            "auth_flow_status": flow_status,
            "auth_flow_error": flow_error,
        }

    def save_client_secret_from_path(self, src_path: str) -> dict[str, Any]:
        src = Path(src_path).expanduser().resolve()
        if not src.is_file():
            raise FileNotFoundError(
                bi(
                    "指定された client_secret.json ファイルが見つかりません。",
                    "Specified client_secret.json file was not found.",
                )
            )
        try:
            raw_text = src.read_text(encoding="utf-8-sig")
            parsed = json.loads(raw_text)
        except Exception as exc:
            raise ValueError(
                bi(f"JSON ファイルの読み込みに失敗しました: {exc}", f"Failed to read JSON file: {exc}")
            ) from exc

        if not isinstance(parsed, dict) or not (
            isinstance(parsed.get("installed"), dict) or isinstance(parsed.get("web"), dict)
        ):
            raise ValueError(
                bi(
                    "Google Cloud Console からダウンロードした OAuth クライアント JSON（installed / Desktop アプリ）を選択してください。",
                    "Select an OAuth client JSON (installed / Desktop app) downloaded from Google Cloud Console.",
                )
            )
        section = parsed.get("installed") or parsed.get("web")
        if not section.get("client_id") or not section.get("client_secret"):
            raise ValueError(
                bi(
                    "client_id または client_secret が含まれていません。",
                    "Missing client_id or client_secret in JSON file.",
                )
            )

        self.oauth_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.client_secret_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.client_secret_path)

        with self._lock:
            self._auth_status = "idle"
            self._auth_error = None
        return self.get_status()

    def start_oauth_flow(self, *, timeout_sec: int = 180) -> dict[str, Any]:
        if not self.client_secret_path.is_file():
            raise ValueError(
                bi(
                    "先に Google OAuth クライアント JSON（client_secret.json）を設定画面から登録してください。",
                    "Register your Google OAuth client JSON (client_secret.json) in Settings first.",
                )
            )
        with self._lock:
            if self._auth_status == "pending" and self._auth_thread and self._auth_thread.is_alive():
                return self.get_status()
            self._auth_status = "pending"
            self._auth_error = None

        success_msg = bi(
            "GochamazeVox の Google Sheets 読み取り専用認証が完了しました。"
            "このブラウザタブを閉じてアプリ画面に戻ってください。",
            "GochamazeVox Google Sheets read-only authentication succeeded. "
            "You may close this browser tab and return to the app.",
        )

        def _worker() -> None:
            try:
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(self.client_secret_path),
                    scopes=READONLY_SCOPES,
                )
                creds = flow.run_local_server(
                    port=0,
                    open_browser=True,
                    timeout_seconds=timeout_sec,
                    success_message=success_msg,
                )
                self.oauth_dir.mkdir(parents=True, exist_ok=True)
                tmp = self.token_path.with_suffix(".json.tmp")
                tmp.write_text(creds.to_json(), encoding="utf-8")
                tmp.replace(self.token_path)
                with self._lock:
                    self._auth_status = "completed"
                    self._auth_error = None
            except Exception as exc:
                logger.warning("Google OAuth flow failed: %s", redact_secrets(str(exc)))
                with self._lock:
                    self._auth_status = "error"
                    self._auth_error = redact_secrets(str(exc))

        t = threading.Thread(target=_worker, name="google-sheets-oauth", daemon=True)
        with self._lock:
            self._auth_thread = t
        t.start()
        return self.get_status()

    def disconnect(self) -> dict[str, Any]:
        if self.token_path.is_file():
            self.token_path.unlink(missing_ok=True)
        with self._lock:
            self._auth_status = "idle"
            self._auth_error = None
        return self.get_status()

    def _get_access_token(self) -> str:
        creds = self._load_credentials()
        if creds is None:
            raise PermissionError(
                bi(
                    "Google スプレッドシートと未連携です。設定画面から Google 読み取り専用ログインを実行してください。",
                    "Not connected to Google Sheets. Sign in with read-only OAuth in Settings.",
                )
            )
        if not creds.valid:
            if creds.expired and creds.refresh_token:
                try:
                    creds.refresh(GoogleAuthRequest())
                    tmp = self.token_path.with_suffix(".json.tmp")
                    tmp.write_text(creds.to_json(), encoding="utf-8")
                    tmp.replace(self.token_path)
                except Exception as exc:
                    raise PermissionError(
                        bi(
                            f"Google 認証トークンの更新に失敗しました。再ログインしてください: {redact_secrets(str(exc))}",
                            f"Failed to refresh Google OAuth token. Please sign in again: {redact_secrets(str(exc))}",
                        )
                    ) from exc
            else:
                raise PermissionError(
                    bi(
                        "Google 認証トークンが期限切れです。設定画面から再ログインしてください。",
                        "Google OAuth token has expired. Please sign in again in Settings.",
                    )
                )
        if not creds.token:
            raise PermissionError(
                bi("Google アクセストークンを取得できませんでした。", "Could not retrieve Google access token.")
            )
        return str(creds.token)

    def _sheets_get(self, url: str, params: dict[str, str]) -> dict[str, Any]:
        token = self._get_access_token()
        headers = {"Authorization": f"Bearer {token}"}
        try:
            resp = httpx.get(url, params=params, headers=headers, timeout=20.0)
        except httpx.HTTPError as exc:
            raise RuntimeError(
                bi(
                    f"Google Sheets API への接続に失敗しました: {redact_secrets(str(exc))}",
                    f"Failed to connect to Google Sheets API: {redact_secrets(str(exc))}",
                )
            ) from exc

        if resp.status_code == 401:
            raise PermissionError(
                bi(
                    "Google 認証が失効しました。設定画面から再ログインしてください。",
                    "Google authentication expired. Please sign in again in Settings.",
                )
            )
        if resp.status_code == 403:
            raise PermissionError(
                bi(
                    "このスプレッドシートへの閲覧権限がないか、Google Cloud プロジェクトで Google Sheets API が有効になっていません。",
                    "No read permission for this spreadsheet, or Google Sheets API is not enabled in your Google Cloud project.",
                )
            )
        if resp.status_code == 404:
            raise FileNotFoundError(
                bi(
                    "指定されたスプレッドシートまたはシート名が見つかりません。URL とシート名を確認してください。",
                    "Spreadsheet or sheet name not found. Check the URL and sheet name.",
                )
            )
        if resp.status_code >= 400:
            detail = redact_secrets(resp.text[:300])
            raise RuntimeError(
                bi(
                    f"Google Sheets API エラー ({resp.status_code}): {detail}",
                    f"Google Sheets API error ({resp.status_code}): {detail}",
                )
            )
        return resp.json()

    def inspect_spreadsheet(self, url_or_id: str) -> dict[str, Any]:
        spreadsheet_id, url_gid = parse_spreadsheet_url(url_or_id)
        url = f"{SHEETS_API_BASE}/{quote(spreadsheet_id, safe='')}"
        data = self._sheets_get(
            url,
            params={
                "fields": "spreadsheetId,properties.title,sheets(properties(sheetId,title,index,gridProperties(rowCount,columnCount)))"
            },
        )
        title = str((data.get("properties") or {}).get("title") or spreadsheet_id)
        sheets: list[dict[str, Any]] = []
        default_sheet_name: str | None = None
        default_sheet_gid: int | None = None

        for s in data.get("sheets") or []:
            props = s.get("properties") or {}
            sid = props.get("sheetId")
            stitle = str(props.get("title") or "")
            grid = props.get("gridProperties") or {}
            sheets.append(
                {
                    "sheet_id": sid,
                    "title": stitle,
                    "index": props.get("index", 0),
                    "row_count": grid.get("rowCount", 0),
                    "column_count": grid.get("columnCount", 0),
                }
            )
            if url_gid is not None and sid == url_gid:
                default_sheet_name = stitle
                default_sheet_gid = sid

        if default_sheet_name is None and sheets:
            default_sheet_name = sheets[0]["title"]
            default_sheet_gid = sheets[0]["sheet_id"]

        return {
            "spreadsheet_id": spreadsheet_id,
            "title": title,
            "url_gid": url_gid,
            "default_sheet_name": default_sheet_name,
            "default_sheet_gid": default_sheet_gid,
            "sheets": sheets,
        }

    def fetch_sheet_rows(
        self,
        url_or_id: str,
        *,
        sheet_name: str | None = None,
        cell_range: str | None = None,
    ) -> dict[str, Any]:
        info = self.inspect_spreadsheet(url_or_id)
        spreadsheet_id = info["spreadsheet_id"]

        target_sheet = (sheet_name or "").strip() or info["default_sheet_name"]
        if not target_sheet:
            raise ValueError("読み込むシートが見つかりません。")

        matched_sheet = next(
            (s for s in info["sheets"] if s["title"] == target_sheet),
            None,
        )
        sheet_gid = matched_sheet["sheet_id"] if matched_sheet else info["default_sheet_gid"]

        cleaned_range = (cell_range or "").strip()
        if cleaned_range:
            if "!" in cleaned_range:
                a1_range = cleaned_range
            else:
                a1_range = f"{_quote_sheet_title(target_sheet)}!{cleaned_range}"
        else:
            a1_range = _quote_sheet_title(target_sheet)

        url = f"{SHEETS_API_BASE}/{quote(spreadsheet_id, safe='')}/values/{quote(a1_range, safe='')}"
        data = self._sheets_get(
            url,
            params={
                "majorDimension": "ROWS",
                "valueRenderOption": "FORMATTED_VALUE",
            },
        )
        raw_values = data.get("values") or []
        rows: list[list[str]] = [["" if c is None else str(c) for c in r] for r in raw_values]
        max_cols = max((len(r) for r in rows), default=0)
        normalized = [r + [""] * (max_cols - len(r)) for r in rows]

        return {
            "spreadsheet_id": spreadsheet_id,
            "title": info["title"],
            "sheet_name": target_sheet,
            "sheet_gid": sheet_gid,
            "cell_range": cleaned_range or None,
            "resolved_range": data.get("range", a1_range),
            "row_count": len(normalized),
            "column_count": max_cols,
            "rows": normalized,
        }
