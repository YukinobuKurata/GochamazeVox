"""Shared loopback transport. No proxy, redirected requests or automatic write retries."""
from __future__ import annotations

import http.client
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_URL = "http://127.0.0.1:8766"
URL_ENV = "GOCHAMAZEVOX_URL"
TIMEOUT_SEC = 120


class AppUnavailable(RuntimeError):
    pass


def supported_version(version: object) -> bool:
    return isinstance(version, str) and re.fullmatch(r"0\.(?:9|10|11|12)\.(?:0|[1-9][0-9]*)", version) is not None


class ToolError(Exception):
    def __init__(self, payload: Any) -> None:
        super().__init__(json.dumps(payload, ensure_ascii=False))
        self.payload = payload


class _LocalOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Client:
    def __init__(self, base_url: str, origin: str = "MCP", *, expect_data_dir: str | None = None) -> None:
        match = re.fullmatch(r"http://127\.0\.0\.1:([0-9]{1,5})/?", base_url)
        if not match or not 1 <= int(match[1]) <= 65535:
            raise ValueError("Use http://127.0.0.1:<port>")
        self.base = base_url.rstrip("/") + "/api/v1"
        self.port = int(match[1])
        self.expected = None
        if expect_data_dir is not None:
            expected = Path(expect_data_dir)
            try:
                valid = expected.is_absolute() and expected.is_dir() and expected.resolve(strict=True) == expected
            except (OSError, RuntimeError, ValueError):
                valid = False
            if not valid:
                raise ValueError("Expected an existing absolute data directory without links")
            self.expected = expected
        self.origin = origin
        self.deadline: float | None = None
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _LocalOnly())

    def call(self, method: str, path: str, body: Any = None) -> Any:
        if path != "/health":
            self._request("GET", "/health")
            if self.expected is not None:
                # Recheck every operation, including each page and after a server restart.
                info = self._request("GET", "/app/info")
                if not self._matches(info):
                    raise ToolError({"status": 409, "error": "wrong_data_directory"})
                if path == "/app/info":
                    return {**info, "port": self.port, "data_dir_verified": True}
        return self._request(method, path, body)

    def _matches(self, info: Any) -> bool:
        if (not isinstance(info, dict) or info.get("app_name") != "GochamazeVox"
                or not supported_version(info.get("version")) or info.get("schema_version") != 9
                or not isinstance(info.get("data_dir"), str) or self.expected is None):
            return False
        try:
            actual = Path(info["data_dir"])
            return (actual == self.expected and actual.resolve(strict=True) == self.expected
                    and actual.is_dir() and actual.samefile(self.expected))
        except (OSError, RuntimeError, ValueError):
            return False

    def _request(self, method: str, path: str, body: Any = None) -> Any:
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(self.base + path, data=data, method=method)
        request.add_header("X-GochamazeVox-Client", self.origin)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        try:
            timeout = TIMEOUT_SEC if self.deadline is None else min(TIMEOUT_SEC, self.deadline - time.perf_counter())
            if timeout <= 0:
                raise AppUnavailable("deadline")
            with self.opener.open(request, timeout=timeout) as response:
                raw = response.read()
            result = json.loads(raw) if raw else None
        except urllib.error.HTTPError as error:
            try:
                parsed = json.loads(error.read())
                code = parsed["error"]["code"]
                if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", code):
                    code = "http_error"
            except (OSError, http.client.HTTPException) as exc:
                raise AppUnavailable(type(exc).__name__) from None
            except (KeyError, ValueError, TypeError):
                code = "http_error"
            finally:
                error.close()
            raise ToolError({"status": error.code, "error": code}) from None
        except (http.client.HTTPException, OSError, ValueError) as error:
            raise AppUnavailable(type(error).__name__) from None
        if path == "/health" and (
            not isinstance(result, dict) or result.get("app_name") != "GochamazeVox"
            or result.get("status") != "ok" or not supported_version(result.get("version"))
        ):
            raise ToolError({"status": 409, "error": "wrong_application"})
        return result
