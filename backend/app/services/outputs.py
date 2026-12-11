"""Files and folders this app has just written (exports, ZIPs, backups, reports), so that the screen can
offer 「フォルダを開く」 for them (Q-12 R-8, R-13). Only paths remembered here can be shown in Explorer:
the screen cannot ask to open an arbitrary path.
"""
from __future__ import annotations

import os
import subprocess
import threading
from pathlib import Path

from app.core.errors import AppError

_MAX = 200
_lock = threading.Lock()
_recent: list[str] = []


def _key(path: Path) -> str:
    return os.path.normcase(str(path.resolve()))


def remember(path: Path | str) -> None:
    key = _key(Path(path))
    with _lock:
        if key in _recent:
            _recent.remove(key)
        _recent.append(key)
        del _recent[:-_MAX]


def reveal(path_text: str) -> Path:
    """Open the folder in Explorer (a folder), or open its folder with the file selected (a file)."""
    path = Path(path_text)
    with _lock:
        known = _key(path) in _recent
    if not known or not path.exists():
        raise AppError("not_found", status=404, params={"what": "output"})
    if os.name != "nt":
        raise AppError("unsupported_platform", status=501)
    target = path.resolve()
    argv = ["explorer.exe", str(target)] if target.is_dir() else ["explorer.exe", f"/select,{target}"]
    subprocess.Popen(argv, shell=False)  # noqa: S603 - fixed program, argument list
    return target
