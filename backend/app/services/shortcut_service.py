"""Windows Explorer shortcut (.lnk) helper for output directories."""
from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

PROJECTS_EXPORT_SHORTCUT_NAME = "_projects - ショートカット.lnk"


def ensure_projects_export_shortcut(folder: Path, exports_projects_dir: Path) -> Path | None:
    """Create a Windows .lnk shortcut pointing to ``exports_projects_dir`` inside ``folder``.

    Never raises on COM/shell errors so audio synthesis and folder opening remain resilient.
    """
    if os.name != "nt":
        return None
    try:
        folder.mkdir(parents=True, exist_ok=True)
        exports_projects_dir.mkdir(parents=True, exist_ok=True)
        lnk_path = folder / PROJECTS_EXPORT_SHORTCUT_NAME
        if lnk_path.exists():
            return lnk_path

        env = os.environ.copy()
        env["IRODORI_LNK_PATH"] = str(lnk_path.resolve())
        env["IRODORI_LNK_TARGET"] = str(exports_projects_dir.resolve())
        ps_script = (
            "$ws = New-Object -ComObject WScript.Shell; "
            "$sc = $ws.CreateShortcut($env:IRODORI_LNK_PATH); "
            "$sc.TargetPath = $env:IRODORI_LNK_TARGET; "
            "$sc.Save()"
        )
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            shell=False,
            check=False,
        )
        if proc.returncode != 0:
            logger.warning(
                "Failed to create Windows shortcut %s: %s",
                lnk_path,
                proc.stderr.strip() or f"exit={proc.returncode}",
            )
            return None
        return lnk_path if lnk_path.exists() else None
    except Exception as exc:
        logger.warning("Shortcut creation skipped for %s: %s", folder, exc)
        return None
