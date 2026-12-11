"""Host/Origin check and path safety (docs/ARCHITECTURE.md, chapter 8)."""
from __future__ import annotations

import json
import re
from collections.abc import Iterable
from pathlib import Path
from urllib.parse import urlsplit

from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.errors import error_body

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "[::1]", "::1"})
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def _hostname(host_header: str) -> str:
    host_header = host_header.strip().lower()
    if host_header.startswith("["):
        return host_header.split("]")[0] + "]"
    return host_header.rsplit(":", 1)[0] if ":" in host_header else host_header


class HostOriginMiddleware:
    """Refuse requests whose Host is not loopback (DNS rebinding) and whose Origin is a different site.

    A browser always sends Origin on cross-site and on non-GET requests, so a page on another site
    cannot call this API. ``extra_origins`` is for the Vite dev server only.
    """

    def __init__(self, app: ASGIApp, extra_origins: Iterable[str] = ()) -> None:
        self.app = app
        self.extra_origins = frozenset(o.rstrip("/").lower() for o in extra_origins)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        host = headers.get("host", "")
        origin = headers.get("origin")
        code = None
        if _hostname(host) not in LOOPBACK_HOSTS:
            code = "forbidden_host"
        elif origin is not None and not self._origin_allowed(origin, host):
            code = "forbidden_origin"
        if code is None:
            await self.app(scope, receive, send)
            return
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        body = json.dumps(error_body(code)).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 403,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})

    def _origin_allowed(self, origin: str, host: str) -> bool:
        origin = origin.rstrip("/").lower()
        if origin in self.extra_origins:
            return True
        parts = urlsplit(origin)
        return parts.scheme == "http" and parts.netloc == host.strip().lower()


# --- path safety -------------------------------------------------------------------------------

_RESERVED_NAMES = frozenset(
    {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
)
_FORBIDDEN_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
MAX_NAME_LENGTH = 100
MAX_PATH_LENGTH = 240


def is_safe_name(name: str) -> bool:
    """A single file or folder name that is safe on Windows."""
    if not name or name != name.strip() or name.endswith(".") or len(name) > MAX_NAME_LENGTH:
        return False
    if name in (".", "..") or _FORBIDDEN_CHARS.search(name):
        return False
    return name.split(".", 1)[0].lower() not in _RESERVED_NAMES


def is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
    except ValueError:
        return False
    return True


def safe_join(base: Path, *relative: str) -> Path:
    """Join names under ``base``. Raises ValueError for traversal, reserved names or long paths."""
    for part in relative:
        for segment in part.replace("\\", "/").split("/"):
            if not is_safe_name(segment):
                raise ValueError(f"unsafe path segment: {segment!r}")
    result = base.joinpath(*relative)
    if not is_within(result, base):
        raise ValueError("path escapes the base folder")
    if len(str(result.resolve())) > MAX_PATH_LENGTH:
        raise ValueError("path is too long")
    return result
