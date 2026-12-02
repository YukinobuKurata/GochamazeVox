"""Tests for request-scoped Accept-Language backend i18n (v0.6.0)."""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import AppPaths
from app.core.i18n import bi, get_lang, parse_accept_language, reset_lang, set_lang
from app.domain.config_resolver import resolve_effective_config
from app.domain.lora_compat import check_lora_model_compat, write_tiny_lora_adapter
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    repo_root = Path(__file__).resolve().parents[2]
    app = create_app(
        paths=AppPaths(repo_root=repo_root, user_data_dir=tmp_path / "ud"),
        engine_override=MockTTSEngineAdapter(),
        start_worker=False,
    )
    return TestClient(app)


def test_parse_accept_language_defaults_and_quality_weights() -> None:
    assert parse_accept_language(None) == "ja"
    assert parse_accept_language("") == "ja"
    assert parse_accept_language("ja-JP,ja;q=0.9,en;q=0.8") == "ja"
    assert parse_accept_language("en-US,en;q=0.9,ja;q=0.8") == "en"
    assert parse_accept_language("en") == "en"
    assert parse_accept_language("ja;q=0.5,en;q=0.9") == "en"
    assert parse_accept_language("fr-FR,de;q=0.8") == "en"


def test_config_resolver_and_lora_compat_switch_language(tmp_path: Path) -> None:
    lora_dir = write_tiny_lora_adapter(tmp_path / "small_lora", model_dim=1280)

    # Default (ja)
    assert get_lang() == "ja"
    res_ja = resolve_effective_config(
        app_settings={},
        project_defaults={},
        preset={"base_model": "Aratako/Irodori-TTS-v4-Large", "lora_adapter_path": str(lora_dir), "lora_enabled": True},
        dialogue={"text": ""},
        dialogue_character={},
        dictionary_rules=[],
    )
    assert any("読み上げ用テキストが空" in e for e in res_ja.errors)
    compat_ja = check_lora_model_compat(base_model="Aratako/Irodori-TTS-v4-Large", lora_path=str(lora_dir))
    assert compat_ja.error and "載せられません" in compat_ja.error

    # English context
    tok = set_lang("en")
    try:
        assert bi("日本語", "English") == "English"
        res_en = resolve_effective_config(
            app_settings={},
            project_defaults={},
            preset={"base_model": "Aratako/Irodori-TTS-v4-Large", "lora_adapter_path": str(lora_dir), "lora_enabled": True},
            dialogue={"text": ""},
            dialogue_character={},
            dictionary_rules=[],
        )
        assert any("TTS reading text is empty." in e for e in res_en.errors)
        compat_en = check_lora_model_compat(base_model="Aratako/Irodori-TTS-v4-Large", lora_path=str(lora_dir))
        assert compat_en.error and "cannot be loaded" in compat_en.error
    finally:
        reset_lang(tok)
    assert get_lang() == "ja"


def test_api_routes_respect_accept_language_header(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        # 1. Missing header defaults to Japanese (full backward compatibility)
        r_default = client.get("/api/v1/projects/nonexistent-id")
        assert r_default.status_code == 404
        assert r_default.json()["detail"] == "プロジェクトが見つかりません。"

        # 2. English Accept-Language returns English errors & diagnostics notes
        r_en = client.get("/api/v1/projects/nonexistent-id", headers={"Accept-Language": "en"})
        assert r_en.status_code == 404
        assert r_en.json()["detail"] == "Project not found."

        r_browse_en = client.post(
            "/api/v1/system/browse-files",
            json={"directory": "C:/Windows/System32", "kind": "any"},
            headers={"Accept-Language": "en-US,en;q=0.9"},
        )
        assert r_browse_en.status_code == 403
        assert "outside allowed directories" in r_browse_en.json()["detail"]

        r_diag_en = client.get("/api/v1/system/diagnostics", headers={"Accept-Language": "en"})
        assert r_diag_en.status_code == 200
        notes_en = r_diag_en.json()["engine_capabilities"]["notes"]
        assert any("mock engine" in n.lower() for n in notes_en)

        # 3. Japanese Accept-Language returns Japanese
        r_diag_ja = client.get("/api/v1/system/diagnostics", headers={"Accept-Language": "ja"})
        assert r_diag_ja.status_code == 200
        notes_ja = r_diag_ja.json()["engine_capabilities"]["notes"]
        assert any("モックエンジン" in n for n in notes_ja)
