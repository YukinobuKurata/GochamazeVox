"""System integrity check, incomplete audio detection, safe cache cleanup, logs & diagnostics bundle."""
from __future__ import annotations

import json
import platform
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.config import APP_DISPLAY_NAME, APP_VERSION, AppPaths
from app.core.i18n import bi
from app.core.security import is_secret_relative_path, redact_secrets
from app.db.database import Database, utc_now_iso
from app.engines.base import TTSEngineAdapter
from app.services.audio_service import check_ffmpeg, inspect_wav
from app.services.repository import StudioRepository


def _folder_stats(root: Path) -> dict[str, int]:
    if not root.is_dir():
        return {"files": 0, "bytes": 0}
    files = 0
    total = 0
    for p in root.rglob("*"):
        if p.is_file():
            files += 1
            try:
                total += p.stat().st_size
            except OSError:
                pass
    return {"files": files, "bytes": total}


def _find_orphan_tmp_files(paths: AppPaths) -> list[Path]:
    found: list[Path] = []
    for folder in (paths.takes_dir, paths.variants_dir, paths.previews_dir, paths.backups_dir, paths.exports_dir):
        if not folder.is_dir():
            continue
        for p in folder.rglob("*"):
            if not p.is_file():
                continue
            name_low = p.name.lower()
            if name_low.endswith(".tmp") or ".tmp." in name_low:
                found.append(p)
    return found


def run_integrity_check(
    *,
    db: Database,
    paths: AppPaths,
    repo: StudioRepository,
    sync_incomplete: bool = False,
) -> dict[str, Any]:
    """Run SQLite PRAGMA checks, verify WAV audio takes/variants, and collect disk & cache stats."""
    settings = repo.get_app_settings()
    min_free_bytes = max(0, int(settings.get("min_free_disk_mb", 500) or 500)) * 1024 * 1024

    # 1. SQLite integrity & FK check
    with db.readonly() as conn:
        ic_rows = conn.execute("PRAGMA integrity_check;").fetchall()
        db_messages = [str(r[0]) for r in ic_rows]
        db_ok = len(db_messages) == 1 and db_messages[0].lower() == "ok"

        fk_rows = conn.execute("PRAGMA foreign_key_check;").fetchall()
        fk_violations = len(fk_rows)

        takes = conn.execute("SELECT id, file_path, is_incomplete FROM audio_takes").fetchall()
        variants = conn.execute("SELECT id, file_path FROM audio_variants").fetchall()

    # 2. Verify audio take & variant files non-destructively
    issues: list[dict[str, str]] = []
    missing_takes = 0
    incomplete_takes = 0
    incomplete_take_ids: list[str] = []
    valid_take_ids: list[str] = []

    for row in takes:
        t_id = str(row["id"])
        fp = Path(str(row["file_path"]))
        if not fp.is_file():
            missing_takes += 1
            incomplete_take_ids.append(t_id)
            issues.append(
                {
                    "kind": "take",
                    "id": t_id,
                    "file_path": str(fp),
                    "reason": bi("ファイルが見つかりません", "File not found"),
                }
            )
            continue
        try:
            meta = inspect_wav(fp)
            if not meta.get("is_valid"):
                incomplete_takes += 1
                incomplete_take_ids.append(t_id)
                issues.append(
                    {
                        "kind": "take",
                        "id": t_id,
                        "file_path": str(fp),
                        "reason": bi("不完全または0フレームのWAVです", "Incomplete or 0-frame WAV file"),
                    }
                )
            else:
                valid_take_ids.append(t_id)
        except Exception as exc:
            incomplete_takes += 1
            incomplete_take_ids.append(t_id)
            issues.append(
                {
                    "kind": "take",
                    "id": t_id,
                    "file_path": str(fp),
                    "reason": bi(f"WAVヘッダー破損: {exc}", f"Corrupted WAV header: {exc}"),
                }
            )

    missing_variants = 0
    incomplete_variants = 0
    for row in variants:
        v_id = str(row["id"])
        fp = Path(str(row["file_path"]))
        if not fp.is_file():
            missing_variants += 1
            issues.append(
                {
                    "kind": "variant",
                    "id": v_id,
                    "file_path": str(fp),
                    "reason": bi("派生音声ファイルが見つかりません", "AudioVariant file not found"),
                }
            )
            continue
        try:
            meta = inspect_wav(fp)
            if not meta.get("is_valid"):
                incomplete_variants += 1
                issues.append(
                    {
                        "kind": "variant",
                        "id": v_id,
                        "file_path": str(fp),
                        "reason": bi("不完全な派生WAVです", "Incomplete AudioVariant WAV file"),
                    }
                )
        except Exception as exc:
            incomplete_variants += 1
            issues.append(
                {
                    "kind": "variant",
                    "id": v_id,
                    "file_path": str(fp),
                    "reason": bi(f"派生WAVヘッダー破損: {exc}", f"Corrupted AudioVariant WAV header: {exc}"),
                }
            )

    if sync_incomplete and (incomplete_take_ids or valid_take_ids):
        with db.transaction() as conn:
            for tid in incomplete_take_ids:
                conn.execute("UPDATE audio_takes SET is_incomplete = 1 WHERE id = ?", (tid,))
            for tid in valid_take_ids:
                conn.execute("UPDATE audio_takes SET is_incomplete = 0 WHERE id = ? AND is_incomplete != 0", (tid,))

    # 3. Disk usage & per-directory storage summary
    usage = shutil.disk_usage(paths.user_data_dir.resolve())
    storage = {
        "database": _folder_stats(paths.db_path.parent),
        "outputs_takes": _folder_stats(paths.takes_dir),
        "outputs_variants": _folder_stats(paths.variants_dir),
        "assets": _folder_stats(paths.assets_dir),
        "exports": _folder_stats(paths.exports_dir),
        "backups": _folder_stats(paths.backups_dir),
        "cache_previews": _folder_stats(paths.previews_dir),
        "cache_waveforms": _folder_stats(paths.waveforms_dir),
        "logs": _folder_stats(paths.logs_dir),
    }

    orphan_tmps = _find_orphan_tmp_files(paths)
    orphan_bytes = 0
    for p in orphan_tmps:
        try:
            orphan_bytes += p.stat().st_size
        except OSError:
            pass

    return {
        "db_ok": db_ok,
        "db_messages": db_messages,
        "foreign_key_ok": fk_violations == 0,
        "foreign_key_violations": fk_violations,
        "disk": {
            "total_bytes": int(usage.total),
            "used_bytes": int(usage.used),
            "free_bytes": int(usage.free),
            "min_free_bytes": int(min_free_bytes),
            "low_space_warning": int(usage.free) < int(min_free_bytes),
        },
        "storage": storage,
        "audio_check": {
            "total_takes": len(takes),
            "missing_takes": missing_takes,
            "incomplete_takes": incomplete_takes,
            "total_variants": len(variants),
            "missing_variants": missing_variants,
            "incomplete_variants": incomplete_variants,
            "issues": issues[:200],
        },
        "orphan_tmp_files": {
            "count": len(orphan_tmps),
            "bytes": orphan_bytes,
        },
    }


def cleanup_cache(
    paths: AppPaths,
    *,
    previews: bool = True,
    waveforms: bool = True,
    orphan_tmp: bool = True,
) -> dict[str, Any]:
    """Safely clear disposable preview/waveform caches and leftover .tmp files only."""
    deleted_files = 0
    freed_bytes = 0
    details = {"previews": 0, "waveforms": 0, "orphan_tmp": 0}

    def _purge_dir(target_dir: Path, key: str) -> None:
        nonlocal deleted_files, freed_bytes
        if not target_dir.is_dir():
            return
        for p in list(target_dir.rglob("*")):
            if not p.is_file():
                continue
            if is_secret_relative_path(p.name):
                continue
            try:
                sz = p.stat().st_size
                p.unlink()
                deleted_files += 1
                freed_bytes += sz
                details[key] += 1
            except OSError:
                continue

    if previews:
        _purge_dir(paths.previews_dir, "previews")
    if waveforms:
        _purge_dir(paths.waveforms_dir, "waveforms")
    if orphan_tmp:
        for p in _find_orphan_tmp_files(paths):
            try:
                sz = p.stat().st_size
                p.unlink()
                deleted_files += 1
                freed_bytes += sz
                details["orphan_tmp"] += 1
            except OSError:
                continue

    return {
        "deleted_files": deleted_files,
        "freed_bytes": freed_bytes,
        "details": details,
    }


def read_recent_logs(
    paths: AppPaths,
    *,
    lines: int = 120,
    level: str | None = None,
) -> dict[str, Any]:
    """Read tail of backend.log with secret redaction enforced."""
    log_path = (paths.logs_dir / "backend.log").resolve()
    limit = max(1, min(1000, int(lines)))
    if not log_path.is_file():
        return {
            "log_path": str(log_path),
            "total_lines": 0,
            "returned_lines": 0,
            "lines": [],
        }
    raw_lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    level_upper = (level or "").strip().upper()
    if level_upper in {"INFO", "WARNING", "ERROR", "CRITICAL"}:
        filtered = [ln for ln in raw_lines if f"[{level_upper}]" in ln]
    else:
        filtered = raw_lines
    tail = [redact_secrets(ln) for ln in filtered[-limit:]]
    return {
        "log_path": str(log_path),
        "total_lines": len(raw_lines),
        "returned_lines": len(tail),
        "lines": tail,
    }


def export_diagnostics_bundle(
    *,
    db: Database,
    paths: AppPaths,
    repo: StudioRepository,
    engine: TTSEngineAdapter,
) -> dict[str, Any]:
    """Write a privacy-safe troubleshooting diagnostics JSON (excludes OAuth secrets & dialogue text)."""
    out_dir = (paths.exports_dir / "diagnostics").resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().astimezone().strftime("%y%m%d_%H%M%S")
    dest = out_dir / f"irodori_diagnostics_{ts}.json"

    integrity = run_integrity_check(db=db, paths=paths, repo=repo, sync_incomplete=False)
    logs = read_recent_logs(paths, lines=200)

    table_counts: dict[str, int] = {}
    with db.readonly() as conn:
        for tbl in (
            "projects",
            "characters",
            "character_presets",
            "dialogues",
            "dialogue_characters",
            "generation_jobs",
            "audio_takes",
            "audio_variants",
            "dictionaries",
            "dictionary_entries",
            "audio_assets",
            "audio_reuse_links",
        ):
            row = conn.execute(f"SELECT COUNT(*) AS c FROM {tbl}").fetchone()
            table_counts[tbl] = int(row["c"]) if row else 0
        mig_row = conn.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()
        db_schema_version = int(mig_row["v"] or 0) if mig_row else 0

    payload = {
        "export_type": "irodori_diagnostics_bundle",
        "schema_version": 1,
        "generated_at": utc_now_iso(),
        "privacy_notice": (
            "本ファイルには Google OAuth 認証情報・トークン・台本本文は含まれません。"
            "ログ内の秘密情報パターンは自動マスクされています。"
        ),
        "app": {
            "name": APP_DISPLAY_NAME,
            "version": APP_VERSION,
            "db_schema_version": db_schema_version,
        },
        "environment": {
            "platform": platform.platform(),
            "python_version": sys.version,
            "sqlite_version": sqlite3.sqlite_version,
            "ffmpeg": check_ffmpeg(),
        },
        "engine": {
            "status": engine.status(),
            "capabilities": engine.capabilities().__dict__,
        },
        "table_counts": table_counts,
        "integrity": integrity,
        "recent_logs": logs["lines"],
    }

    tmp_dest = dest.with_suffix(".json.tmp")
    tmp_dest.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_dest.replace(dest)
    return {
        "saved_path": str(dest),
        "filename": dest.name,
        "file_size": dest.stat().st_size,
    }
