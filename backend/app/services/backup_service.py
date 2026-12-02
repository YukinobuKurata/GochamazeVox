"""SQLite online backup, portable ZIP archive creation, dry-run validation, and safe restore."""
from __future__ import annotations

import hashlib
import json
import logging
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.config import APP_VERSION, AppPaths
from app.core.security import (
    ZipSecurityError,
    ensure_sufficient_disk_space,
    is_secret_relative_path,
    safe_extract_zip_member,
    sanitize_filename_segment,
    validate_zip_archive,
)
from app.db.database import Database, dumps_json, new_id, utc_now_iso
from app.db.migrations import MIGRATIONS, run_migrations
from app.services.repository import StudioRepository

logger = logging.getLogger("app.backup")

BACKUP_SCHEMA_VERSION = 1
CURRENT_DB_SCHEMA_VERSION = MIGRATIONS[-1][0]
EXCLUDED_NOTICE = (
    "Google OAuth 認証情報（config/google_oauth/）、ログ、キャッシュ、"
    "既存のバックアップ、および外部の大容量モデル・LoRA・参照音声ファイルは"
    "セキュリティと容量保護のためバックアップ ZIP から除外されています。"
)

SENSITIVE_LOCAL_DEFAULT_KEYS = frozenset(
    {
        "client_secret",
        "access_token",
        "refresh_token",
        "token",
        "api_key",
        "password",
        "secret",
    }
)


def _local_timestamp() -> str:
    return datetime.now().astimezone().strftime("%y%m%d_%H%M%S")


def _local_date_yyyymmdd() -> str:
    return datetime.now().astimezone().strftime("%Y%m%d")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _check_sqlite_integrity(db_path: Path) -> tuple[bool, list[str], int, dict[str, int]]:
    """Verify SQLite DB integrity, schema version, and key row counts."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("PRAGMA integrity_check;").fetchall()
        messages = [str(r[0]) for r in rows]
        ok = len(messages) == 1 and messages[0].lower() == "ok"

        schema_ver = 0
        has_mig = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
        ).fetchone()
        if has_mig:
            ver_row = conn.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()
            schema_ver = int(ver_row["v"] or 0) if ver_row else 0

        counts: dict[str, int] = {}
        for tbl in (
            "projects",
            "characters",
            "character_presets",
            "dialogues",
            "dialogue_characters",
            "audio_takes",
            "audio_variants",
            "dictionaries",
            "dictionary_entries",
            "audio_assets",
            "audio_reuse_links",
        ):
            exists = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                (tbl,),
            ).fetchone()
            if exists:
                cnt_row = conn.execute(f"SELECT COUNT(*) AS c FROM {tbl}").fetchone()
                counts[tbl] = int(cnt_row["c"]) if cnt_row else 0
            else:
                counts[tbl] = 0
        return ok, messages, schema_ver, counts
    finally:
        conn.close()


def _sanitize_local_defaults_bytes(src_path: Path) -> bytes | None:
    if not src_path.is_file():
        return None
    try:
        parsed = json.loads(src_path.read_text(encoding="utf-8-sig"))
    except Exception:
        return None
    if not isinstance(parsed, dict):
        return None
    cleaned = {
        k: v
        for k, v in parsed.items()
        if str(k).lower() not in SENSITIVE_LOCAL_DEFAULT_KEYS
        and "secret" not in str(k).lower()
        and "token" not in str(k).lower()
        and "password" not in str(k).lower()
    }
    return (json.dumps(cleaned, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _dir_size_and_count(root: Path) -> tuple[int, int]:
    if not root.is_dir():
        return 0, 0
    total_bytes = 0
    count = 0
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        if ".tmp" in p.name.lower() or p.name.startswith("."):
            continue
        if is_secret_relative_path(p.relative_to(root)):
            continue
        try:
            total_bytes += p.stat().st_size
            count += 1
        except OSError:
            continue
    return total_bytes, count


def estimate_backup_sizes(paths: AppPaths) -> dict[str, Any]:
    """Return estimated payload sizes for DB-only vs DB+audio full backups."""
    db_bytes = paths.db_path.stat().st_size if paths.db_path.is_file() else 0
    takes_bytes, takes_count = _dir_size_and_count(paths.takes_dir)
    variants_bytes, variants_count = _dir_size_and_count(paths.variants_dir)
    assets_bytes, assets_count = _dir_size_and_count(paths.assets_dir)
    audio_total = takes_bytes + variants_bytes + assets_bytes
    return {
        "db_bytes": db_bytes,
        "takes_bytes": takes_bytes,
        "takes_files": takes_count,
        "variants_bytes": variants_bytes,
        "variants_files": variants_count,
        "assets_bytes": assets_bytes,
        "assets_files": assets_count,
        "db_only_estimate_bytes": db_bytes + 4096,
        "with_audio_estimate_bytes": db_bytes + audio_total + 8192,
        "excluded_notice": EXCLUDED_NOTICE,
    }


def _collect_managed_audio_files(paths: AppPaths) -> list[tuple[str, Path]]:
    """Collect managed takes, variants, and user-data/assets files safely (excluding secrets/tmp)."""
    collected: list[tuple[str, Path]] = []
    ud_root = paths.user_data_dir.resolve()
    for folder in (paths.takes_dir, paths.variants_dir, paths.assets_dir):
        if not folder.is_dir():
            continue
        for file_path in sorted(folder.rglob("*")):
            if not file_path.is_file():
                continue
            if file_path.name.startswith(".") or ".tmp" in file_path.name.lower():
                continue
            if file_path.suffix.lower() == ".lnk":
                continue
            try:
                rel = file_path.resolve().relative_to(ud_root).as_posix()
            except ValueError:
                continue
            if is_secret_relative_path(rel):
                continue
            collected.append((rel, file_path.resolve()))
    return collected


def _min_free_bytes(repo: StudioRepository) -> int:
    settings = repo.get_app_settings()
    mb = settings.get("min_free_disk_mb", 500)
    try:
        return max(0, int(mb)) * 1024 * 1024
    except Exception:
        return 500 * 1024 * 1024


def create_full_backup(
    *,
    db: Database,
    paths: AppPaths,
    repo: StudioRepository,
    include_audio: bool = False,
    backup_kind: str = "manual_full",
    note: str = "",
    destination_dir: Path | None = None,
) -> dict[str, Any]:
    """Create a consistent SQLite online backup ZIP (DB + safe config [+ optional managed audio])."""
    target_dir = (
        Path(destination_dir).expanduser().resolve()
        if destination_dir is not None
        else paths.backups_dir.resolve()
    )
    target_dir.mkdir(parents=True, exist_ok=True)

    est = estimate_backup_sizes(paths)
    needed = (
        est["with_audio_estimate_bytes"] if include_audio else est["db_only_estimate_bytes"]
    ) + _min_free_bytes(repo)
    ensure_sufficient_disk_space(target_dir, required_bytes=needed)

    ts = _local_timestamp()
    if backup_kind == "auto_daily":
        filename = f"auto_{_local_date_yyyymmdd()}_{datetime.now().astimezone().strftime('%H%M%S')}.zip"
    else:
        suffix = "full_with_audio" if include_audio else "db_only"
        filename = f"irodori_backup_{suffix}_{ts}.zip"
    dest_zip = target_dir / sanitize_filename_segment(filename, fallback=f"backup_{ts}.zip", max_length=160)
    tmp_zip = dest_zip.with_name(f".{dest_zip.name}.tmp")

    with tempfile.TemporaryDirectory(prefix="irodori_bak_") as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        snapshot_db = tmp_dir / "irodori_studio.db"
        db.backup_to(snapshot_db)
        ok, integrity_msgs, db_schema_ver, counts = _check_sqlite_integrity(snapshot_db)
        if not ok:
            raise RuntimeError(f"SQLite 整合性チェックに失敗したためバックアップを中止しました: {integrity_msgs}")

        manifest_files: list[dict[str, Any]] = []
        audio_file_count = 0

        try:
            with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
                # 1. SQLite database snapshot
                db_rel = "database/irodori_studio.db"
                zf.write(snapshot_db, arcname=db_rel)
                manifest_files.append(
                    {
                        "path": db_rel,
                        "size": snapshot_db.stat().st_size,
                        "sha256": _sha256_file(snapshot_db),
                    }
                )

                # 2. Sanitized local_defaults.json (never includes google_oauth or secrets)
                safe_defaults = _sanitize_local_defaults_bytes(paths.local_defaults_path)
                if safe_defaults is not None:
                    cfg_rel = "config/local_defaults.json"
                    zf.writestr(cfg_rel, safe_defaults)
                    manifest_files.append(
                        {
                            "path": cfg_rel,
                            "size": len(safe_defaults),
                            "sha256": _sha256_bytes(safe_defaults),
                        }
                    )

                # 3. Optional managed audio files (takes, variants, user-data/assets)
                if include_audio:
                    for rel_posix, abs_path in _collect_managed_audio_files(paths):
                        if is_secret_relative_path(rel_posix):
                            continue
                        # WAV is largely incompressible; STORED is faster and avoids CPU spikes
                        compress_type = (
                            zipfile.ZIP_STORED
                            if abs_path.suffix.lower() in {".wav", ".flac", ".mp3", ".png", ".jpg", ".webp"}
                            else zipfile.ZIP_DEFLATED
                        )
                        zf.write(abs_path, arcname=rel_posix, compress_type=compress_type)
                        manifest_files.append(
                            {
                                "path": rel_posix,
                                "size": abs_path.stat().st_size,
                                "sha256": _sha256_file(abs_path),
                            }
                        )
                        audio_file_count += 1

                # 4. Manifest
                manifest = {
                    "backup_schema_version": BACKUP_SCHEMA_VERSION,
                    "backup_type": "full",
                    "backup_kind": backup_kind,
                    "app_version": APP_VERSION,
                    "db_schema_version": db_schema_ver,
                    "created_at": utc_now_iso(),
                    "include_audio": bool(include_audio),
                    "audio_file_count": audio_file_count,
                    "note": str(note or "").strip(),
                    "counts": counts,
                    "excluded_notice": EXCLUDED_NOTICE,
                    "files": manifest_files,
                }
                zf.writestr(
                    "backup_manifest.json",
                    json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
                )

            # Final double-check: guarantee zero secret entries exist in produced ZIP
            with zipfile.ZipFile(tmp_zip, "r") as verify_zf:
                for name in verify_zf.namelist():
                    if is_secret_relative_path(name):
                        raise RuntimeError(f"秘密情報パスが検出されたためバックアップを破棄しました: {name}")

            tmp_zip.replace(dest_zip)
        except Exception:
            if tmp_zip.exists():
                tmp_zip.unlink(missing_ok=True)
            raise

    logger.info(
        "Created full backup %s (include_audio=%s, size=%d bytes)",
        dest_zip.name,
        include_audio,
        dest_zip.stat().st_size,
    )
    return {
        "filename": dest_zip.name,
        "path": str(dest_zip),
        "backup_type": "full",
        "backup_kind": backup_kind,
        "include_audio": bool(include_audio),
        "file_size": dest_zip.stat().st_size,
        "audio_file_count": audio_file_count,
        "counts": counts,
        "db_schema_version": db_schema_ver,
        "created_at": manifest["created_at"],
        "excluded_notice": EXCLUDED_NOTICE,
    }


def create_project_backup(
    *,
    db: Database,
    paths: AppPaths,
    repo: StudioRepository,
    project_id: str,
    include_audio: bool = False,
    note: str = "",
    destination_dir: Path | None = None,
) -> dict[str, Any]:
    """Create a portable project-scoped ZIP backup (project JSON + Takes/Variants metadata [+ optional WAVs])."""
    exported = repo.export_project(project_id)
    if not exported:
        raise KeyError("プロジェクトが見つかりません。")

    project = repo.get_project(project_id)
    assert project is not None
    dialogues = repo.list_project_dialogues(project_id)

    target_dir = (
        Path(destination_dir).expanduser().resolve()
        if destination_dir is not None
        else paths.backups_dir.resolve()
    )
    target_dir.mkdir(parents=True, exist_ok=True)

    # Collect Takes & Variants per (external_id, sort_order, character_slug)
    audio_entries_to_pack: list[tuple[str, Path]] = []
    takes_meta_count = 0
    variants_meta_count = 0
    estimated_audio_bytes = 0
    audio_records_by_key: dict[str, dict[str, Any]] = {}

    for d_idx, dlg in enumerate(dialogues):
        for a in dlg.get("assignments") or []:
            dc_id = a["id"]
            key = f"{d_idx}:{a['character_slug']}"
            takes = repo.list_takes(dc_id)
            variants = repo.list_variants(dc_id)

            take_items: list[dict[str, Any]] = []
            take_num_by_id: dict[str, int] = {}
            for t in takes:
                take_num = int(t["take_number"])
                take_num_by_id[t["id"]] = take_num
                arc_path: str | None = None
                src_p = Path(t["file_path"])
                if include_audio and src_p.is_file() and not is_secret_relative_path(src_p.name):
                    safe_name = sanitize_filename_segment(src_p.name, fallback=f"take{take_num:03d}.wav")
                    arc_path = f"audio/takes/{d_idx:04d}_{sanitize_filename_segment(a['character_slug'])}_{take_num:03d}_{safe_name}"
                    audio_entries_to_pack.append((arc_path, src_p.resolve()))
                    estimated_audio_bytes += src_p.stat().st_size
                take_items.append(
                    {
                        "take_number": take_num,
                        "original_filename": src_p.name,
                        "archive_path": arc_path,
                        "file_size": int(t.get("file_size") or 0),
                        "duration_ms": int(t.get("duration_ms") or 0),
                        "sample_rate": int(t.get("sample_rate") or 48000),
                        "channels": int(t.get("channels") or 1),
                        "used_seed": t.get("used_seed"),
                        "snapshot": t.get("snapshot") or {},
                        "effective_generation_hash": t.get("effective_generation_hash") or "",
                        "review_status": t.get("review_status") or "unreviewed",
                        "issue_tags": t.get("issue_tags") or [],
                        "notes": t.get("notes") or "",
                        "is_incomplete": bool(t.get("is_incomplete", False)),
                        "created_at": t.get("created_at") or utc_now_iso(),
                    }
                )
                takes_meta_count += 1

            variant_items: list[dict[str, Any]] = []
            variant_key_by_id: dict[str, tuple[int, int]] = {}
            for v in variants:
                src_take_num = take_num_by_id.get(v["source_take_id"])
                if src_take_num is None:
                    continue
                v_num = int(v.get("variant_number") or 1)
                variant_key_by_id[v["id"]] = (src_take_num, v_num)
                arc_path = None
                src_p = Path(v["file_path"])
                if include_audio and src_p.is_file() and not is_secret_relative_path(src_p.name):
                    safe_name = sanitize_filename_segment(src_p.name, fallback=f"v{v_num:02d}.wav")
                    arc_path = f"audio/variants/{d_idx:04d}_{sanitize_filename_segment(a['character_slug'])}_t{src_take_num:03d}_v{v_num:02d}_{safe_name}"
                    audio_entries_to_pack.append((arc_path, src_p.resolve()))
                    estimated_audio_bytes += src_p.stat().st_size
                variant_items.append(
                    {
                        "source_take_number": src_take_num,
                        "variant_number": v_num,
                        "variant_type": v.get("variant_type") or "post_speed",
                        "post_speed": float(v.get("post_speed") or 1.0),
                        "params": v.get("params") or {},
                        "original_filename": src_p.name,
                        "archive_path": arc_path,
                        "file_size": int(v.get("file_size") or 0),
                        "duration_ms": int(v.get("duration_ms") or 0),
                        "sample_rate": int(v.get("sample_rate") or 48000),
                        "channels": int(v.get("channels") or 1),
                        "review_status": v.get("review_status") or "unreviewed",
                        "issue_tags": v.get("issue_tags") or [],
                        "notes": v.get("notes") or "",
                        "created_at": v.get("created_at") or utc_now_iso(),
                    }
                )
                variants_meta_count += 1

            selected_type = a.get("selected_audio_type")
            selected_id = a.get("selected_audio_id")
            selected_take_number = take_num_by_id.get(selected_id) if (selected_type == "take" and selected_id) else None
            selected_variant_ref = (
                list(variant_key_by_id[selected_id])
                if (selected_type == "variant" and selected_id in variant_key_by_id)
                else None
            )

            audio_records_by_key[key] = {
                "generation_status": a.get("generation_status") or "not_generated",
                "selected_audio_type": selected_type if (selected_take_number or selected_variant_ref) else None,
                "selected_take_number": selected_take_number,
                "selected_variant_ref": selected_variant_ref,
                "takes": take_items,
                "variants": variant_items,
            }

    ensure_sufficient_disk_space(target_dir, required_bytes=estimated_audio_bytes + _min_free_bytes(repo))

    ts = _local_timestamp()
    proj_prefix = str(project_id)[:8]
    safe_proj = sanitize_filename_segment(project["name"], fallback="project", max_length=50)
    suffix = "with_audio" if include_audio else "meta_only"
    zip_name = f"project_{proj_prefix}_{safe_proj}_{suffix}_{ts}.irodori-project-backup.zip"
    dest_zip = target_dir / sanitize_filename_segment(zip_name, fallback=f"project_{ts}.zip", max_length=160)
    tmp_zip = dest_zip.with_name(f".{dest_zip.name}.tmp")

    project_payload = {
        "project_export": exported,
        "audio_records": audio_records_by_key,
    }
    project_json_bytes = json.dumps(project_payload, ensure_ascii=False, indent=2).encode("utf-8")

    manifest_files: list[dict[str, Any]] = []
    try:
        with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            zf.writestr("project_backup.json", project_json_bytes)
            manifest_files.append(
                {
                    "path": "project_backup.json",
                    "size": len(project_json_bytes),
                    "sha256": _sha256_bytes(project_json_bytes),
                }
            )

            for arc_path, abs_path in audio_entries_to_pack:
                if is_secret_relative_path(arc_path):
                    continue
                zf.write(abs_path, arcname=arc_path, compress_type=zipfile.ZIP_STORED)
                manifest_files.append(
                    {
                        "path": arc_path,
                        "size": abs_path.stat().st_size,
                        "sha256": _sha256_file(abs_path),
                    }
                )

            counts = {
                "projects": 1,
                "dialogues": len(dialogues),
                "audio_takes": takes_meta_count,
                "audio_variants": variants_meta_count,
            }
            manifest = {
                "backup_schema_version": BACKUP_SCHEMA_VERSION,
                "backup_type": "project",
                "backup_kind": "manual_project",
                "app_version": APP_VERSION,
                "db_schema_version": CURRENT_DB_SCHEMA_VERSION,
                "created_at": utc_now_iso(),
                "project_id": project_id,
                "project_name": project["name"],
                "include_audio": bool(include_audio),
                "audio_file_count": len(audio_entries_to_pack),
                "note": str(note or "").strip(),
                "counts": counts,
                "excluded_notice": EXCLUDED_NOTICE,
                "files": manifest_files,
            }
            zf.writestr(
                "backup_manifest.json",
                json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
            )

        tmp_zip.replace(dest_zip)
    except Exception:
        if tmp_zip.exists():
            tmp_zip.unlink(missing_ok=True)
        raise

    return {
        "filename": dest_zip.name,
        "path": str(dest_zip),
        "backup_type": "project",
        "backup_kind": "manual_project",
        "project_id": project_id,
        "project_name": project["name"],
        "include_audio": bool(include_audio),
        "file_size": dest_zip.stat().st_size,
        "audio_file_count": len(audio_entries_to_pack),
        "counts": counts,
        "created_at": manifest["created_at"],
        "excluded_notice": EXCLUDED_NOTICE,
    }


def inspect_backup_zip(zip_path: Path) -> dict[str, Any]:
    """Dry-run validate a backup ZIP (Zip Slip, bomb limits, schema compatibility, SHA-256)."""
    src = Path(zip_path).expanduser().resolve()
    infos = validate_zip_archive(src)

    errors: list[str] = []
    warnings: list[str] = []

    names = [info.filename for info in infos]
    for name in names:
        if is_secret_relative_path(name):
            errors.append(f"秘密情報とみられるファイルが含まれています: {name}")

    with zipfile.ZipFile(src, "r") as zf:
        if "backup_manifest.json" not in names:
            raise ZipSecurityError("backup_manifest.json が見つからないため、GochamazeVox のバックアップ ZIP ではありません。")
        try:
            manifest = json.loads(zf.read("backup_manifest.json").decode("utf-8"))
        except Exception as exc:
            raise ZipSecurityError(f"backup_manifest.json の解析に失敗しました: {exc}") from exc

        if not isinstance(manifest, dict):
            raise ZipSecurityError("backup_manifest.json の形式が不正です。")

        backup_type = str(manifest.get("backup_type") or "")
        if backup_type not in {"full", "project"}:
            errors.append(f"未対応のバックアップ種別です: {backup_type}")

        schema_ver = int(manifest.get("backup_schema_version") or 0)
        if schema_ver != BACKUP_SCHEMA_VERSION:
            errors.append(
                f"未対応のバックアップ形式バージョンです（{schema_ver} / 対応: {BACKUP_SCHEMA_VERSION}）。"
            )

        db_schema_ver = int(manifest.get("db_schema_version") or 0)
        if db_schema_ver > CURRENT_DB_SCHEMA_VERSION:
            errors.append(
                f"このバックアップは新しいバージョンのデータベース（v{db_schema_ver}）で作成されているため、"
                f"現在のアプリ（v{CURRENT_DB_SCHEMA_VERSION}）では復元できません。アプリを更新してください。"
            )
        elif backup_type == "full" and 0 < db_schema_ver < CURRENT_DB_SCHEMA_VERSION:
            warnings.append(
                f"旧スキーマ（v{db_schema_ver}）のバックアップです。復元時に現行スキーマ（v{CURRENT_DB_SCHEMA_VERSION}）へ自動移行されます。"
            )

        manifest_files = manifest.get("files") or []
        if not isinstance(manifest_files, list) or not manifest_files:
            errors.append("backup_manifest.json にファイル一覧が含まれていません。")

        name_set = set(names)
        verified_count = 0
        total_uncompressed = 0
        for entry in manifest_files:
            if not isinstance(entry, dict):
                continue
            rel = str(entry.get("path") or "")
            expected_hash = str(entry.get("sha256") or "")
            if rel not in name_set:
                errors.append(f"マニフェスト記載のファイルが ZIP 内に見つかりません: {rel}")
                continue
            h = hashlib.sha256()
            size = 0
            with zf.open(rel, "r") as stream:
                while True:
                    chunk = stream.read(1024 * 1024)
                    if not chunk:
                        break
                    h.update(chunk)
                    size += len(chunk)
            total_uncompressed += size
            if expected_hash and h.hexdigest() != expected_hash:
                errors.append(f"チェックサム（SHA-256）が一致しません（破損の可能性）: {rel}")
            else:
                verified_count += 1

        if backup_type == "full" and "database/irodori_studio.db" not in name_set:
            errors.append("全体バックアップに必要な database/irodori_studio.db が含まれていません。")
        if backup_type == "project" and "project_backup.json" not in name_set:
            errors.append("プロジェクトバックアップに必要な project_backup.json が含まれていません。")

    return {
        "valid": len(errors) == 0,
        "compatible": len(errors) == 0,
        "path": str(src),
        "filename": src.name,
        "file_size": src.stat().st_size,
        "total_uncompressed_bytes": total_uncompressed,
        "backup_type": backup_type,
        "backup_kind": manifest.get("backup_kind", ""),
        "app_version": manifest.get("app_version", ""),
        "db_schema_version": db_schema_ver,
        "current_db_schema_version": CURRENT_DB_SCHEMA_VERSION,
        "created_at": manifest.get("created_at", ""),
        "project_name": manifest.get("project_name"),
        "include_audio": bool(manifest.get("include_audio", False)),
        "audio_file_count": int(manifest.get("audio_file_count") or 0),
        "verified_files": verified_count,
        "note": str(manifest.get("note") or ""),
        "counts": manifest.get("counts") or {},
        "excluded_notice": manifest.get("excluded_notice") or EXCLUDED_NOTICE,
        "warnings": warnings,
        "errors": errors,
    }


def _replace_live_database_via_online_backup(src_db_path: Path, target_db: Database) -> None:
    """Atomically overwrite *target_db* from *src_db_path* using SQLite Online Backup API."""
    src_conn = sqlite3.connect(str(src_db_path))
    dst_conn = target_db.connect()
    try:
        src_conn.backup(dst_conn)
        dst_conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
    finally:
        dst_conn.close()
        src_conn.close()


def restore_full_backup(
    *,
    zip_path: Path,
    db: Database,
    paths: AppPaths,
    repo: StudioRepository,
    running_jobs: int = 0,
) -> dict[str, Any]:
    """Safely restore a full backup ZIP with automatic pre-restore snapshot & rollback on failure."""
    if running_jobs > 0:
        raise RuntimeError(
            "音声生成ジョブが実行中のため全体復元を実行できません。生成が完了または停止してから再実行してください。"
        )

    inspection = inspect_backup_zip(zip_path)
    if inspection["backup_type"] != "full":
        raise ValueError("全体バックアップ形式の ZIP ではありません（プロジェクト単位の復元を使用してください）。")
    if not inspection["valid"]:
        raise ValueError("バックアップ ZIP の検証に失敗しました: " + " / ".join(inspection["errors"]))

    ensure_sufficient_disk_space(
        paths.user_data_dir,
        required_bytes=int(inspection["total_uncompressed_bytes"]) + _min_free_bytes(repo),
    )

    ts = _local_timestamp()
    pre_restore_dir = (paths.backups_dir / f"pre-restore_{ts}").resolve()
    pre_restore_dir.mkdir(parents=True, exist_ok=True)
    pre_restore_db = pre_restore_dir / "irodori_studio.db"
    db.backup_to(pre_restore_db)

    restored_audio_files = 0
    overwritten_audio_files = 0

    with tempfile.TemporaryDirectory(prefix="irodori_restore_") as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        src = Path(zip_path).expanduser().resolve()
        with zipfile.ZipFile(src, "r") as zf:
            infos = validate_zip_archive(src)
            info_map = {info.filename: info for info in infos}

            # 1. Extract and validate DB first
            extracted_db = safe_extract_zip_member(zf, info_map["database/irodori_studio.db"], tmp_dir)
            ok, msgs, _, _ = _check_sqlite_integrity(extracted_db)
            if not ok:
                raise ValueError(f"ZIP 内の SQLite DB が破損しています: {msgs}")

            # 2. Apply DB restore with rollback guard
            try:
                _replace_live_database_via_online_backup(extracted_db, db)
                applied_migs = run_migrations(db)
                live_ok, live_msgs, _, restored_counts = _check_sqlite_integrity(db.db_path)
                if not live_ok:
                    raise RuntimeError(f"復元後の DB 整合性チェックに失敗しました: {live_msgs}")

                # 3. Restore managed audio files (takes / variants / assets) safely
                ud_root = paths.user_data_dir.resolve()
                for rel_name, info in info_map.items():
                    if info.is_dir() or is_secret_relative_path(rel_name):
                        continue
                    if not (
                        rel_name.startswith("outputs/")
                        or rel_name.startswith("assets/")
                    ):
                        continue
                    dest_target = (ud_root / Path(*rel_name.split("/"))).resolve()
                    if ud_root not in dest_target.parents:
                        raise ZipSecurityError(f"不正な復元先パスです: {rel_name}")
                    if dest_target.is_file():
                        backup_overwritten = pre_restore_dir / "overwritten_files" / Path(*rel_name.split("/"))
                        backup_overwritten.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(dest_target, backup_overwritten)
                        overwritten_audio_files += 1
                    safe_extract_zip_member(zf, info, ud_root)
                    restored_audio_files += 1
            except Exception as exc:
                logger.exception("Full backup restore failed; rolling back from %s", pre_restore_db)
                try:
                    _replace_live_database_via_online_backup(pre_restore_db, db)
                except Exception:
                    logger.exception("Rollback failed after restore error")
                raise RuntimeError(
                    f"復元に失敗したため、直前の状態（{pre_restore_dir.name}）へ自動ロールバックしました: {exc}"
                ) from exc

    logger.info(
        "Restored full backup %s (audio=%d, pre_restore=%s)",
        Path(zip_path).name,
        restored_audio_files,
        pre_restore_dir,
    )
    return {
        "restored": True,
        "backup_type": "full",
        "source_zip": str(Path(zip_path).expanduser().resolve()),
        "pre_restore_backup_dir": str(pre_restore_dir),
        "pre_restore_db_path": str(pre_restore_db),
        "applied_migrations": applied_migs,
        "restored_audio_files": restored_audio_files,
        "overwritten_audio_files": overwritten_audio_files,
        "counts": restored_counts,
    }


def restore_project_backup(
    *,
    zip_path: Path,
    db: Database,
    paths: AppPaths,
    repo: StudioRepository,
    name_override: str | None = None,
) -> dict[str, Any]:
    """Restore a project-scoped backup ZIP non-destructively as a brand-new project."""
    inspection = inspect_backup_zip(zip_path)
    if inspection["backup_type"] != "project":
        raise ValueError("プロジェクト単位のバックアップ ZIP ではありません。")
    if not inspection["valid"]:
        raise ValueError("バックアップ ZIP の検証に失敗しました: " + " / ".join(inspection["errors"]))

    ensure_sufficient_disk_space(
        paths.user_data_dir,
        required_bytes=int(inspection["total_uncompressed_bytes"]) + _min_free_bytes(repo),
    )

    src = Path(zip_path).expanduser().resolve()
    infos = validate_zip_archive(src)
    info_map = {info.filename: info for info in infos}

    with zipfile.ZipFile(src, "r") as zf:
        raw_payload = json.loads(zf.read("project_backup.json").decode("utf-8"))
        project_export = raw_payload.get("project_export")
        audio_records = raw_payload.get("audio_records") or {}
        if not isinstance(project_export, dict):
            raise ValueError("project_backup.json にプロジェクト本体が含まれていません。")

        imported = repo.import_project(project_export, name_override=name_override)
        new_proj = imported["project"]
        new_proj_id = new_proj["id"]
        new_dialogues = repo.list_project_dialogues(new_proj_id)

        ts = _local_timestamp()
        restored_takes_dir = (paths.takes_dir / new_proj_id / f"restored_{ts}").resolve()
        restored_variants_dir = (paths.variants_dir / new_proj_id / f"restored_{ts}").resolve()

        restored_takes = 0
        restored_variants = 0
        restored_audio_files = 0

        for d_idx, dlg in enumerate(new_dialogues):
            for a in dlg.get("assignments") or []:
                dc_id = a["id"]
                key = f"{d_idx}:{a['character_slug']}"
                rec = audio_records.get(key)
                if not isinstance(rec, dict):
                    continue

                take_id_by_num: dict[int, str] = {}
                variant_id_by_ref: dict[tuple[int, int], str] = {}

                with db.transaction() as conn:
                    for t_item in rec.get("takes") or []:
                        arc_path = t_item.get("archive_path")
                        if not arc_path or arc_path not in info_map:
                            continue
                        extracted_path = safe_extract_zip_member(
                            zf,
                            info_map[arc_path],
                            restored_takes_dir,
                            relative_override=Path(arc_path).name,
                        )
                        restored_audio_files += 1
                        take_id = new_id()
                        t_num = int(t_item.get("take_number") or 1)
                        take_id_by_num[t_num] = take_id
                        conn.execute(
                            """
                            INSERT INTO audio_takes (
                                id, dialogue_character_id, job_id, take_number,
                                file_path, file_size, duration_ms, sample_rate, channels,
                                used_seed, snapshot_json, effective_generation_hash,
                                review_status, issue_tags_json, notes, is_incomplete, created_at
                            ) VALUES (?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                take_id,
                                dc_id,
                                t_num,
                                str(extracted_path),
                                extracted_path.stat().st_size,
                                int(t_item.get("duration_ms") or 0),
                                int(t_item.get("sample_rate") or 48000),
                                int(t_item.get("channels") or 1),
                                t_item.get("used_seed"),
                                dumps_json(t_item.get("snapshot") or {}),
                                str(t_item.get("effective_generation_hash") or ""),
                                str(t_item.get("review_status") or "unreviewed"),
                                dumps_json(t_item.get("issue_tags") or []),
                                str(t_item.get("notes") or ""),
                                1 if t_item.get("is_incomplete") else 0,
                                str(t_item.get("created_at") or utc_now_iso()),
                            ),
                        )
                        restored_takes += 1

                    for v_item in rec.get("variants") or []:
                        src_t_num = int(v_item.get("source_take_number") or 0)
                        src_take_id = take_id_by_num.get(src_t_num)
                        arc_path = v_item.get("archive_path")
                        if not src_take_id or not arc_path or arc_path not in info_map:
                            continue
                        extracted_path = safe_extract_zip_member(
                            zf,
                            info_map[arc_path],
                            restored_variants_dir,
                            relative_override=Path(arc_path).name,
                        )
                        restored_audio_files += 1
                        v_id = new_id()
                        v_num = int(v_item.get("variant_number") or 1)
                        variant_id_by_ref[(src_t_num, v_num)] = v_id
                        conn.execute(
                            """
                            INSERT INTO audio_variants (
                                id, source_take_id, dialogue_character_id, variant_number,
                                variant_type, post_speed, params_json, file_path,
                                file_size, duration_ms, sample_rate, channels,
                                review_status, issue_tags_json, notes, created_at
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                v_id,
                                src_take_id,
                                dc_id,
                                v_num,
                                str(v_item.get("variant_type") or "post_speed"),
                                float(v_item.get("post_speed") or 1.0),
                                dumps_json(v_item.get("params") or {}),
                                str(extracted_path),
                                extracted_path.stat().st_size,
                                int(v_item.get("duration_ms") or 0),
                                int(v_item.get("sample_rate") or 48000),
                                int(v_item.get("channels") or 1),
                                str(v_item.get("review_status") or "unreviewed"),
                                dumps_json(v_item.get("issue_tags") or []),
                                str(v_item.get("notes") or ""),
                                str(v_item.get("created_at") or utc_now_iso()),
                            ),
                        )
                        restored_variants += 1

                    # Restore generation_status and adopted audio pointer
                    sel_type = rec.get("selected_audio_type")
                    sel_audio_id: str | None = None
                    if sel_type == "take" and rec.get("selected_take_number") is not None:
                        sel_audio_id = take_id_by_num.get(int(rec["selected_take_number"]))
                    elif sel_type == "variant" and isinstance(rec.get("selected_variant_ref"), list) and len(rec["selected_variant_ref"]) == 2:
                        ref_pair = (int(rec["selected_variant_ref"][0]), int(rec["selected_variant_ref"][1]))
                        sel_audio_id = variant_id_by_ref.get(ref_pair)

                    if take_id_by_num:
                        conn.execute(
                            """
                            UPDATE dialogue_characters
                            SET generation_status = 'generated',
                                selected_audio_type = ?,
                                selected_audio_id = ?,
                                updated_at = ?
                            WHERE id = ?
                            """,
                            (
                                sel_type if sel_audio_id else None,
                                sel_audio_id,
                                utc_now_iso(),
                                dc_id,
                            ),
                        )

    return {
        "restored": True,
        "backup_type": "project",
        "project": new_proj,
        "imported_dialogues": imported["imported_dialogues"],
        "imported_assignments": imported["imported_assignments"],
        "created_characters": imported["created_characters"],
        "restored_takes": restored_takes,
        "restored_variants": restored_variants,
        "restored_audio_files": restored_audio_files,
    }


def list_backups(paths: AppPaths) -> list[dict[str, Any]]:
    """List managed backup ZIP and DB snapshots inside user-data/backups/."""
    bdir = paths.backups_dir.resolve()
    bdir.mkdir(parents=True, exist_ok=True)
    items: list[dict[str, Any]] = []
    for entry in bdir.iterdir():
        if entry.name.startswith(".") or entry.name.endswith(".tmp"):
            continue
        if entry.is_file() and entry.suffix.lower() in {".zip", ".db"}:
            stat = entry.stat()
            item: dict[str, Any] = {
                "filename": entry.name,
                "path": str(entry),
                "format": "zip" if entry.suffix.lower() == ".zip" else "db",
                "file_size": stat.st_size,
                "modified_at": datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(timespec="seconds"),
                "backup_type": "legacy_db",
                "backup_kind": "pre_migrate" if "migrate" in entry.name.lower() else "db_snapshot",
                "include_audio": False,
                "project_name": None,
                "counts": {},
                "note": "",
            }
            if entry.suffix.lower() == ".zip":
                try:
                    with zipfile.ZipFile(entry, "r") as zf:
                        if "backup_manifest.json" in zf.namelist():
                            m = json.loads(zf.read("backup_manifest.json").decode("utf-8"))
                            item["backup_type"] = m.get("backup_type", "full")
                            item["backup_kind"] = m.get("backup_kind", "manual_full")
                            item["include_audio"] = bool(m.get("include_audio", False))
                            item["project_name"] = m.get("project_name")
                            item["counts"] = m.get("counts") or {}
                            item["note"] = str(m.get("note") or "")
                            item["created_at"] = m.get("created_at") or item["modified_at"]
                except Exception:
                    item["backup_type"] = "corrupted_zip"
            items.append(item)
        elif entry.is_dir() and entry.name.startswith("pre-restore_"):
            db_f = entry / "irodori_studio.db"
            size = sum(p.stat().st_size for p in entry.rglob("*") if p.is_file())
            stat = entry.stat()
            items.append(
                {
                    "filename": entry.name,
                    "path": str(db_f if db_f.is_file() else entry),
                    "format": "pre_restore_dir",
                    "file_size": size,
                    "modified_at": datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(timespec="seconds"),
                    "backup_type": "pre_restore",
                    "backup_kind": "pre_restore",
                    "include_audio": (entry / "overwritten_files").is_dir(),
                    "project_name": None,
                    "counts": {},
                    "note": "復元前の自動退避スナップショット",
                }
            )
    items.sort(key=lambda x: x["modified_at"], reverse=True)
    return items


def delete_backup(paths: AppPaths, filename: str) -> dict[str, Any]:
    """Delete a single managed backup file inside user-data/backups/ (strict path guard)."""
    clean_name = str(filename or "").strip()
    if not clean_name or "/" in clean_name or "\\" in clean_name or ".." in clean_name:
        raise ValueError("不正なバックアップファイル名です。")
    bdir = paths.backups_dir.resolve()
    target = (bdir / clean_name).resolve()
    if target.parent != bdir:
        raise ValueError("許可されていないパスのバックアップは削除できません。")
    if not target.exists():
        raise FileNotFoundError("指定されたバックアップが見つかりません。")
    if target.is_dir():
        if not target.name.startswith("pre-restore_"):
            raise ValueError("管理対象外のフォルダは削除できません。")
        shutil.rmtree(target)
    else:
        target.unlink()
    return {"deleted": True, "filename": clean_name}


def prune_auto_backups(paths: AppPaths, retention: int = 10) -> list[str]:
    """Keep only the newest *retention* daily auto backups (never deletes manual or pre-restore backups)."""
    keep = max(1, int(retention))
    bdir = paths.backups_dir.resolve()
    if not bdir.is_dir():
        return []
    autos = sorted(
        [p for p in bdir.glob("auto_*.zip") if p.is_file()],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    removed: list[str] = []
    for old in autos[keep:]:
        try:
            old.unlink()
            removed.append(old.name)
        except OSError:
            continue
    return removed


def run_daily_auto_backup_if_needed(
    *,
    db: Database,
    paths: AppPaths,
    repo: StudioRepository,
) -> dict[str, Any]:
    """Create at most one lightweight DB-only auto backup per local calendar day and prune old ones."""
    settings = repo.get_app_settings()
    if not bool(settings.get("auto_backup_enabled", True)):
        return {"ran": False, "reason": "disabled"}

    bdir = paths.backups_dir.resolve()
    bdir.mkdir(parents=True, exist_ok=True)
    today_prefix = f"auto_{_local_date_yyyymmdd()}_"
    existing_today = list(bdir.glob(f"{today_prefix}*.zip"))
    if existing_today:
        return {
            "ran": False,
            "reason": "already_exists_today",
            "existing": existing_today[0].name,
        }

    created = create_full_backup(
        db=db,
        paths=paths,
        repo=repo,
        include_audio=False,
        backup_kind="auto_daily",
        note="起動時自動バックアップ（日次・DBのみ）",
    )
    retention = int(settings.get("auto_backup_retention", 10) or 10)
    pruned = prune_auto_backups(paths, retention=retention)
    return {"ran": True, "created": created, "pruned": pruned}
