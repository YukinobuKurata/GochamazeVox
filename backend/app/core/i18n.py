"""Lightweight request-scoped Accept-Language i18n helper (zero external dependencies).

Defaults to ``"ja"`` when no ``Accept-Language`` header is sent so all existing tests
and CLI/automation callers keep exact backward compatibility.
"""
from __future__ import annotations

from contextvars import ContextVar, Token
from typing import Any, Literal

Lang = Literal["ja", "en"]

_LANG_VAR: ContextVar[Lang] = ContextVar("gochamazevox_lang", default="ja")


def parse_accept_language(header: str | None) -> Lang:
    """Resolve ``Accept-Language`` header into ``'ja'`` or ``'en'`` (defaults to ``'ja'``)."""
    if not header or not header.strip():
        return "ja"

    candidates: list[tuple[float, int, str]] = []
    for idx, raw_part in enumerate(header.split(",")):
        part = raw_part.strip()
        if not part:
            continue
        segments = [s.strip() for s in part.split(";")]
        tag = segments[0].lower()
        if not tag or tag == "*":
            continue
        weight = 1.0
        for param in segments[1:]:
            if param.lower().startswith("q="):
                try:
                    weight = float(param[2:].strip())
                except ValueError:
                    weight = 0.0
        candidates.append((weight, -idx, tag))

    if not candidates:
        return "ja"

    candidates.sort(reverse=True)
    for _weight, _neg_idx, tag in candidates:
        if tag == "ja" or tag.startswith("ja-") or tag.startswith("ja_"):
            return "ja"
        if tag == "en" or tag.startswith("en-") or tag.startswith("en_"):
            return "en"
    # Non-Japanese explicit language preference falls back to English
    return "en"


def get_lang() -> Lang:
    return _LANG_VAR.get()


def set_lang(lang: Lang) -> Token[Lang]:
    return _LANG_VAR.set(lang)


def reset_lang(token: Token[Lang]) -> None:
    _LANG_VAR.reset(token)


def bi(ja: str, en: str) -> str:
    """Return English text when the current request prefers English, else Japanese."""
    return en if _LANG_VAR.get() == "en" else ja


class RequestLanguageMiddleware:
    """Pure ASGI middleware that binds Accept-Language into ContextVar per request."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        accept_lang: str | None = None
        for key, value in scope.get("headers") or ():
            if key.lower() == b"accept-language":
                accept_lang = value.decode("latin-1", errors="ignore")
                break
        token = set_lang(parse_accept_language(accept_lang))
        try:
            await self.app(scope, receive, send)
        finally:
            reset_lang(token)
