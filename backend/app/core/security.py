"""Security helpers: local-only guards, path validation, Windows-safe filenames, log redaction."""
from __future__ import annotations

import re
import shutil
import unicodedata
import zipfile
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlparse

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.i18n import bi

WINDOWS_RESERVED_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)

INVALID_FILENAME_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
TEXT_PLACEHOLDER_RE = re.compile(r"\{text(?::(\d+))?\}", re.IGNORECASE)
DEFAULT_TEXT_EXCERPT_CHARS = 30
MAX_TEXT_EXCERPT_CHARS = 60
BEARER_PATTERN_RE = re.compile(r"(?i)(bearer\s+)([^\s'\",}]+)")
SECRET_PATTERN_RE = re.compile(
    r"(?i)(token|api[_-]?key|client[_-]?secret|password|refresh[_-]?token)"
    r"(\s*[:=]\s*['\"]?)([^\s'\",}]+)"
)
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "[::1]"})


def sanitize_filename_segment(value: str, fallback: str = "item", max_length: int = 80) -> str:
    """Return a single Windows-safe path segment (never contains separators or reserved names)."""
    normalized = unicodedata.normalize("NFC", str(value or "")).strip()
    cleaned = INVALID_FILENAME_CHARS_RE.sub("_", normalized)
    cleaned = cleaned.replace("..", "_").strip(" .")
    if not cleaned:
        cleaned = fallback
    stem_upper = cleaned.split(".")[0].upper()
    if stem_upper in WINDOWS_RESERVED_NAMES:
        cleaned = f"_{cleaned}"
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length].rstrip(" .")
    return cleaned or fallback


def format_local_yymmdd(dt: datetime | None = None) -> str:
    """Return local-timezone YYMMDD string (e.g. 2026-11-30 -> '261130')."""
    if dt is None:
        local_dt = datetime.now().astimezone()
    elif dt.tzinfo is not None:
        local_dt = dt.astimezone()
    else:
        local_dt = dt
    return local_dt.strftime("%y%m%d")


def format_target_seconds_tag(speed_mode: Any, target_seconds: Any) -> str:
    """Format conditional filename suffix for target-duration mode (e.g. ``_3.5s``, ``_3s``)."""
    if str(speed_mode or "").strip().lower() != "seconds":
        return ""
    if target_seconds is None or isinstance(target_seconds, bool):
        return ""
    try:
        val = float(target_seconds)
    except (TypeError, ValueError):
        return ""
    if val <= 0 or val != val or val in (float("inf"), float("-inf")):
        return ""
    formatted = f"{val:.2f}".rstrip("0").rstrip(".")
    return f"_{formatted}s"


def format_filename_text_excerpt(
    raw_text: str, max_chars: int = DEFAULT_TEXT_EXCERPT_CHARS
) -> str:
    """Sanitize dialogue text for Windows filenames and truncate to `max_chars` (1..60)."""
    limit = max(1, min(int(max_chars), MAX_TEXT_EXCERPT_CHARS))
    normalized = unicodedata.normalize("NFC", str(raw_text or ""))
    # Collapse newlines/tabs and remove Windows-forbidden characters cleanly
    cleaned = re.sub(r"[\r\n\t]+", " ", normalized)
    cleaned = INVALID_FILENAME_CHARS_RE.sub("", cleaned)
    cleaned = cleaned.replace("..", "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ._")
    if len(cleaned) > limit:
        cleaned = cleaned[:limit].rstrip(" ._")
    return sanitize_filename_segment(cleaned, fallback="text", max_length=limit)


def build_safe_filename(
    template: str,
    variables: dict[str, str],
    default_ext: str = ".wav",
    optional_variables: dict[str, str] | None = None,
) -> str:
    """Render a filename template safely without allowing directory traversal.

    ``optional_variables`` are substituted literally (including space-containing keys
    like ``Speaker Inversion``) and allow empty-string replacements without falling
    back to the placeholder name when the feature is inactive.
    Supports ``{text}`` (default 30 chars) and ``{text:N}`` (1..60 chars).
    """
    working = template
    if optional_variables:
        for key, raw_val in optional_variables.items():
            clean_val = (
                sanitize_filename_segment(raw_val, fallback="")
                if str(raw_val or "").strip()
                else ""
            )
            working = working.replace(f"{{{key}}}", clean_val)
            lower_key = key.lower()
            if lower_key != key:
                working = working.replace(f"{{{lower_key}}}", clean_val)

    # Resolve {text} and {text:N} before str.format() so ':N' is not treated as a format spec
    if "text" in variables and TEXT_PLACEHOLDER_RE.search(working):
        raw_text_val = str(variables.get("text") or "")

        def _replace_text(match: re.Match[str]) -> str:
            width = int(match.group(1)) if match.group(1) else DEFAULT_TEXT_EXCERPT_CHARS
            return format_filename_text_excerpt(raw_text_val, max_chars=width)

        working = TEXT_PLACEHOLDER_RE.sub(_replace_text, working)

    safe_vars = {
        k: sanitize_filename_segment(v, fallback=k)
        for k, v in variables.items()
        if k != "text"
    }
    fmt_vars = dict(safe_vars)
    if "YYMMDD" in fmt_vars and "yymmdd" not in fmt_vars:
        fmt_vars["yymmdd"] = fmt_vars["YYMMDD"]
    try:
        rendered = working.format(**fmt_vars)
    except Exception:
        rendered = "_".join(safe_vars.values())
    # Strip any accidental path separators from template itself
    rendered = rendered.replace("/", "_").replace("\\", "_")
    name = sanitize_filename_segment(rendered, fallback="audio", max_length=140)
    if default_ext and not name.lower().endswith(default_ext.lower()):
        name = f"{name}{default_ext}"
    return name


def resolve_unique_file_path(directory: Path, filename: str) -> Path:
    """Return a non-colliding file path inside directory (never overwrites existing files)."""
    safe_name = sanitize_filename_segment(filename, fallback="audio.wav", max_length=160)
    base_dir = directory.resolve()
    candidate = (base_dir / safe_name).resolve()
    if base_dir not in candidate.parents:
        raise ValueError("Resolved filename escapes target directory.")
    if not candidate.exists():
        return candidate
    stem = candidate.stem
    suffix = candidate.suffix
    for idx in range(2, 10000):
        alt = (base_dir / f"{stem}_{idx:03d}{suffix}").resolve()
        if not alt.exists():
            return alt
    raise RuntimeError(f"Could not allocate unique filename for {safe_name}")


def is_path_within_roots(target: Path, allowed_roots: Iterable[Path]) -> bool:
    """Check whether resolved target lies within at least one allowed root directory."""
    try:
        resolved_target = target.expanduser().resolve(strict=False)
    except Exception:
        return False
    for root in allowed_roots:
        try:
            resolved_root = root.expanduser().resolve(strict=False)
        except Exception:
            continue
        if resolved_target == resolved_root or resolved_root in resolved_target.parents:
            return True
    return False


def collect_allowed_roots(user_data_dir: Path, settings: dict) -> list[Path]:
    roots: list[Path] = [user_data_dir.resolve()]
    candidates: list[str] = []
    for key in ("irodori_tts_dir", "speaker_inversion_dir", "lora_dir"):
        val = settings.get(key)
        if isinstance(val, str) and val.strip():
            candidates.append(val.strip())
    for key in ("reference_audio_dirs", "character_image_dirs", "allowed_asset_roots"):
        vals = settings.get(key)
        if isinstance(vals, list):
            for v in vals:
                if isinstance(v, str) and v.strip():
                    candidates.append(v.strip())
    for raw in candidates:
        p = Path(raw).expanduser()
        if p.exists():
            roots.append(p.resolve())
    return roots


def redact_secrets(text: str) -> str:
    """Mask potential tokens/API keys before writing logs."""
    masked = BEARER_PATTERN_RE.sub(r"\1***REDACTED***", text)
    return SECRET_PATTERN_RE.sub(r"\1\2***REDACTED***", masked)


SECRET_PATH_SEGMENTS = frozenset({"google_oauth", ".git", ".ssh", ".aws"})
SECRET_FILENAME_SUBSTRINGS = (
    "client_secret",
    "token.json",
    "credentials",
    "id_rsa",
    "studio_server.pid",
)
SECRET_FILE_SUFFIXES = frozenset({".pem", ".key", ".p12", ".pfx", ".env"})
CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


class DiskSpaceError(RuntimeError):
    """Raised when the target drive does not have enough free space."""

    def __init__(self, message: str, *, free_bytes: int, required_bytes: int) -> None:
        super().__init__(message)
        self.free_bytes = free_bytes
        self.required_bytes = required_bytes


class ZipSecurityError(ValueError):
    """Raised when a ZIP archive violates Zip Slip, symlink, or decompression bomb guards."""


def is_secret_relative_path(rel_path: str | Path) -> bool:
    """Return True if *rel_path* points to credentials, OAuth tokens, or private keys."""
    raw = str(rel_path or "").replace("\\", "/").strip()
    if not raw:
        return False
    parts = [p.lower() for p in PurePosixPath(raw).parts if p not in ("", ".")]
    for seg in parts:
        if seg in SECRET_PATH_SEGMENTS:
            return True
    name = parts[-1] if parts else ""
    if name == ".env" or name.startswith(".env."):
        return True
    if any(sub in name for sub in SECRET_FILENAME_SUBSTRINGS):
        return True
    suffix = Path(name).suffix.lower()
    return suffix in SECRET_FILE_SUFFIXES


def sanitize_csv_cell(value: Any, *, escape_formulas: bool = False) -> str:
    """Convert cell value to string; optionally neutralize spreadsheet formula prefixes."""
    text = "" if value is None else str(value)
    if not escape_formulas or not text:
        return text
    if text[0] in CSV_FORMULA_PREFIXES:
        return f"'{text}"
    return text


def ensure_sufficient_disk_space(
    target_dir: Path,
    required_bytes: int = 500 * 1024 * 1024,
) -> dict[str, int]:
    """Verify free disk space on the volume containing *target_dir*."""
    probe = Path(target_dir).expanduser().resolve()
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    usage = shutil.disk_usage(probe)
    req = max(0, int(required_bytes))
    if usage.free < req:
        free_mb = usage.free / (1024 * 1024)
        req_mb = req / (1024 * 1024)
        raise DiskSpaceError(
            bi(
                f"ディスクの空き容量が不足しています（空き: {free_mb:.1f} MB / 必要目安: {req_mb:.1f} MB）。"
                "不要なファイルやキャッシュを整理してから再実行してください。",
                f"Insufficient free disk space (Free: {free_mb:.1f} MB / Required: {req_mb:.1f} MB). "
                "Please free up disk space or clear caches before retrying.",
            ),
            free_bytes=int(usage.free),
            required_bytes=req,
        )
    return {
        "total_bytes": int(usage.total),
        "used_bytes": int(usage.used),
        "free_bytes": int(usage.free),
        "required_bytes": req,
    }


def _normalize_safe_zip_member_path(member_name: str) -> PurePosixPath:
    if not member_name or "\x00" in member_name:
        raise ZipSecurityError(
            bi("ZIP 内に不正なエントリ名が含まれています。", "ZIP archive contains an invalid entry name.")
        )
    normalized = member_name.replace("\\", "/")
    if normalized.startswith("/") or normalized.startswith("//"):
        raise ZipSecurityError(
            bi(
                f"ZIP 内に絶対パスが含まれています: {member_name}",
                f"ZIP archive contains an absolute path: {member_name}",
            )
        )
    if len(normalized) >= 2 and normalized[1] == ":" and normalized[0].isalpha():
        raise ZipSecurityError(
            bi(
                f"ZIP 内にドライブ指定パスが含まれています: {member_name}",
                f"ZIP archive contains a drive-qualified path: {member_name}",
            )
        )
    posix = PurePosixPath(normalized)
    for part in posix.parts:
        if part in ("..", ""):
            raise ZipSecurityError(
                bi(
                    f"ZIP 内にパストラバーサル（..）が含まれています: {member_name}",
                    f"ZIP archive contains path traversal (..): {member_name}",
                )
            )
    return posix


def validate_zip_archive(
    zip_path: Path,
    *,
    max_files: int = 20000,
    max_total_bytes: int = 10 * 1024 * 1024 * 1024,
    max_single_file_bytes: int = 2 * 1024 * 1024 * 1024,
    max_compression_ratio: float = 200.0,
) -> list[zipfile.ZipInfo]:
    """Inspect a ZIP archive and block Zip Slip, symlinks, and decompression bombs."""
    src = Path(zip_path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(
            bi(f"ZIP ファイルが見つかりません: {src}", f"ZIP file not found: {src}")
        )
    if not zipfile.is_zipfile(src):
        raise ZipSecurityError(
            bi("有効な ZIP アーカイブではありません。", "Not a valid ZIP archive.")
        )

    with zipfile.ZipFile(src, "r") as zf:
        infos = zf.infolist()
        if len(infos) > max_files:
            raise ZipSecurityError(
                bi(
                    f"ZIP 内のファイル数が上限（{max_files} 件）を超えています（{len(infos)} 件）。",
                    f"ZIP archive exceeds the maximum file limit ({max_files}; found {len(infos)}).",
                )
            )
        total_uncompressed = 0
        for info in infos:
            # Check Unix symlink bit (0o120000) in external_attr
            unix_mode = (info.external_attr >> 16) & 0o170000
            if unix_mode == 0o120000:
                raise ZipSecurityError(
                    bi(
                        f"ZIP 内にシンボリックリンクが含まれているため拒否しました: {info.filename}",
                        f"Rejected ZIP archive containing a symlink: {info.filename}",
                    )
                )
            _normalize_safe_zip_member_path(info.filename)
            if info.is_dir():
                continue
            if info.file_size < 0 or info.file_size > max_single_file_bytes:
                raise ZipSecurityError(
                    bi(
                        f"ZIP 内の単一ファイルサイズが上限を超えています: {info.filename}",
                        f"Single file size inside ZIP exceeds safety limit: {info.filename}",
                    )
                )
            total_uncompressed += info.file_size
            if total_uncompressed > max_total_bytes:
                raise ZipSecurityError(
                    bi(
                        "ZIP 展開後の合計サイズが安全上限を超えています（ZIP 爆弾対策）。",
                        "Total uncompressed ZIP size exceeds safety limit (ZIP bomb protection).",
                    )
                )
            if info.file_size > 1024 * 1024:
                compressed = max(1, info.compress_size)
                ratio = info.file_size / float(compressed)
                if ratio > max_compression_ratio:
                    raise ZipSecurityError(
                        bi(
                            f"異常に高い圧縮率（{ratio:.1f}x）が検出されたため展開を拒否しました: {info.filename}",
                            f"Rejected ZIP entry with abnormally high compression ratio ({ratio:.1f}x): {info.filename}",
                        )
                    )
    return infos


def safe_extract_zip_member(
    zf: zipfile.ZipFile,
    info: zipfile.ZipInfo,
    dest_root: Path,
    *,
    relative_override: str | None = None,
) -> Path:
    """Safely extract a single ZIP member inside *dest_root* with double Zip-Slip checks."""
    rel_posix = _normalize_safe_zip_member_path(relative_override or info.filename)
    root_resolved = dest_root.expanduser().resolve()
    target = (root_resolved / Path(*rel_posix.parts)).resolve()
    if root_resolved != target and root_resolved not in target.parents:
        raise ZipSecurityError(
            bi(
                f"展開先が許可ディレクトリ外を指しています: {info.filename}",
                f"Extraction target escapes allowed directory: {info.filename}",
            )
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    with zf.open(info, "r") as src_stream, open(target, "wb") as dst_stream:
        shutil.copyfileobj(src_stream, dst_stream, length=1024 * 1024)
    return target


def _extract_hostname(host_header: str) -> str:
    raw = host_header.strip()
    if raw.startswith("["):
        end = raw.find("]")
        return raw[: end + 1].lower() if end != -1 else raw.lower()
    return raw.split(":")[0].lower()


def _is_allowed_local_origin(origin: str) -> bool:
    try:
        parsed = urlparse(origin)
    except Exception:
        return False
    if parsed.scheme not in {"http", "https"}:
        return False
    host = (parsed.hostname or "").lower()
    return host in {"127.0.0.1", "localhost", "::1"}


class LocalSecurityMiddleware(BaseHTTPMiddleware):
    """Protect localhost API against DNS rebinding and cross-site state changes."""

    async def dispatch(self, request: Request, call_next):
        host_header = request.headers.get("host", "")
        if host_header:
            hostname = _extract_hostname(host_header)
            # FastAPI TestClient uses 'testserver'
            if hostname not in LOCAL_HOSTS and hostname != "testserver":
                return JSONResponse(
                    status_code=403,
                    content={"detail": f"Disallowed Host header: {hostname}"},
                )

        origin = request.headers.get("origin")
        if origin and not _is_allowed_local_origin(origin):
            return JSONResponse(
                status_code=403,
                content={"detail": f"Disallowed Origin header: {origin}"},
            )

        return await call_next(request)
