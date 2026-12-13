"""Bind the displayed diff to current data, a specific input and a short-lived preview."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from typing import Any

from app.core.errors import AppError
from app.db.database import dumps_json

_KEY = secrets.token_bytes()


class Review:
    def __init__(self, token: str | None):
        self.token = token

    def preview(self, diff: dict[str, Any], state: Any) -> dict | None:
        stamp = self.token.split(".", 1)[0] if self.token else str(int(time.time()))
        data = dumps_json([stamp, diff, state]).encode()
        signature = stamp + "." + hmac.new(_KEY, data, hashlib.sha256).hexdigest()
        if self.token is None:
            return {"preview_token": signature, "changes": diff}
        if (not self.token.isascii() or not hmac.compare_digest(self.token, signature)
                or not 0 <= time.time() - int(stamp) <= 900):
            raise AppError("preview_changed", status=409)
        return None
