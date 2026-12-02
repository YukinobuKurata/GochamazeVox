"""Security tests: localhost Host/Origin guards, path traversal, Windows reserved names, secret redaction."""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import AppPaths
from app.core.security import (
    build_safe_filename,
    redact_secrets,
    resolve_unique_file_path,
    sanitize_filename_segment,
)
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app


def test_windows_filename_sanitization_and_non_overwrite(tmp_path: Path) -> None:
    assert sanitize_filename_segment("CON") == "_CON"
    assert sanitize_filename_segment("nul.wav").startswith("_nul")
    assert "/" not in sanitize_filename_segment("../../evil/file:name?.wav")
    assert "\\" not in sanitize_filename_segment("..\\..\\secret")

    fname = build_safe_filename(
        "{line_id}_{character}_{take}.wav",
        {"line_id": "../0001", "character": "CON", "take": "take001"},
    )
    assert "/" not in fname and "\\" not in fname and ".." not in fname
    assert fname.endswith(".wav")

    p1 = resolve_unique_file_path(tmp_path, "0001_speaker_a.wav")
    p1.write_bytes(b"first")
    p2 = resolve_unique_file_path(tmp_path, "0001_speaker_a.wav")
    assert p2 != p1
    assert p1.read_bytes() == b"first"


def test_secret_redaction() -> None:
    raw = "Authorization: Bearer super_secret_token_123 api_key=my_key_999"
    masked = redact_secrets(raw)
    assert "super_secret_token_123" not in masked
    assert "my_key_999" not in masked
    assert "***REDACTED***" in masked


def test_local_host_origin_and_path_traversal_guards(tmp_path: Path) -> None:
    paths = AppPaths(user_data_dir=tmp_path / "user-data")
    app = create_app(paths=paths, engine_override=MockTTSEngineAdapter(), start_worker=False)
    with TestClient(app) as client:
        # DNS rebinding Host rejected
        r_host = client.get("/api/v1/system/health", headers={"Host": "evil.example.com"})
        assert r_host.status_code == 403

        # Cross-site Origin rejected
        r_origin = client.get("/api/v1/system/health", headers={"Origin": "https://evil.example.com"})
        assert r_origin.status_code == 403

        # Localhost Origin allowed
        r_ok = client.get("/api/v1/system/health", headers={"Origin": "http://127.0.0.1:5173"})
        assert r_ok.status_code == 200

        # Arbitrary filesystem read blocked
        outside = tmp_path / "outside_secret.wav"
        outside.write_bytes(b"RIFF")
        r_media = client.get("/api/v1/files/media", params={"path": str(outside)})
        assert r_media.status_code == 403

        r_browse = client.post("/api/v1/system/browse-files", json={"directory": str(tmp_path)})
        assert r_browse.status_code == 403
