"""Tests for Phase 1.12: 45 official Irodori style emojis and settings export/import."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.config import IRODORI_STYLE_EMOJIS, AppPaths
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    paths = AppPaths(user_data_dir=tmp_path / "user-data")
    app = create_app(paths=paths, engine_override=MockTTSEngineAdapter(), start_worker=False)
    return TestClient(app)


def test_diagnostics_exposes_all_45_official_irodori_emojis(tmp_path: Path) -> None:
    assert len(IRODORI_STYLE_EMOJIS) == 45
    with _make_client(tmp_path) as client:
        res = client.get("/api/v1/system/diagnostics")
        assert res.status_code == 200
        emojis = res.json()["style_emojis"]
        assert len(emojis) == 45
        assert emojis[0]["emoji"] == "👂"
        assert emojis[-1]["emoji"] == "📖"


def test_settings_export_import_and_selective_categories(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        client.put(
            "/api/v1/system/settings",
            json={
                "take_filename_template": "{YYMMDD}_{order}_{character}{LoRA}_{take}.wav",
                "export_filename_template": "{YYMMDD}_{order}_{character}.wav",
                "default_num_steps": 32,
                "lora_dir": "C:/original/loras",
            },
        )
        exp = client.get("/api/v1/system/settings/export")
        assert exp.status_code == 200
        payload = exp.json()
        assert payload["export_type"] == "irodori_settings"
        assert payload["schema_version"] == 1
        assert payload["settings"]["take_filename_template"] == "{YYMMDD}_{order}_{character}{LoRA}_{take}.wav"
        assert payload["settings"]["lora_dir"] == "C:/original/loras"

        # Mutate current settings to different values
        client.put(
            "/api/v1/system/settings",
            json={
                "take_filename_template": "{line_id}.wav",
                "default_num_steps": 50,
                "lora_dir": "D:/local-pc/loras",
            },
        )

        # Import naming ONLY (keep local paths and engine settings untouched)
        payload["ui_theme"] = "dark"
        imp_naming = client.post(
            "/api/v1/system/settings/import",
            json={
                "payload": payload,
                "include_naming": True,
                "include_engine": False,
                "include_paths": False,
            },
        )
        assert imp_naming.status_code == 200
        s1 = imp_naming.json()["settings"]
        assert s1["take_filename_template"] == "{YYMMDD}_{order}_{character}{LoRA}_{take}.wav"
        assert s1["default_num_steps"] == 50
        assert s1["lora_dir"] == "D:/local-pc/loras"
        assert imp_naming.json()["ui_theme"] is None

        # Import engine + paths too
        imp_all = client.post(
            "/api/v1/system/settings/import",
            json={
                "payload": payload,
                "include_naming": True,
                "include_engine": True,
                "include_paths": True,
            },
        )
        assert imp_all.status_code == 200
        s2 = imp_all.json()["settings"]
        assert s2["default_num_steps"] == 32
        assert s2["lora_dir"] == "C:/original/loras"
        assert imp_all.json()["ui_theme"] == "dark"

        # Reject invalid export_type
        bad = client.post(
            "/api/v1/system/settings/import",
            json={"payload": {"export_type": "wrong"}},
        )
        assert bad.status_code == 400


def test_settings_json_dialog_defaults_to_exports_settings_dir(tmp_path: Path) -> None:
    expected_dir = (tmp_path / "user-data" / "exports" / "settings").resolve()
    saved_file = expected_dir / "irodori-settings.irodori-settings.json"

    with (
        patch("app.api.routes.open_native_picker") as picker_mock,
        _make_client(tmp_path) as client,
    ):
        picker_mock.return_value = {"cancelled": False, "paths": [str(saved_file)]}
        res = client.post(
            "/api/v1/system/save-json-dialog",
            json={
                "category": "settings",
                "suggested_filename": "irodori-settings.irodori-settings.json",
                "payload": {"export_type": "irodori_settings", "settings": {}},
            },
        )
        assert res.status_code == 200
        assert Path(picker_mock.call_args.kwargs["initial_dir"]).resolve() == expected_dir
        assert saved_file.is_file()


def test_dictionary_entry_update_and_blank_validation(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        dicts = client.get("/api/v1/dictionaries").json()
        dict_id = dicts[0]["id"]
        created = client.post(
            f"/api/v1/dictionaries/{dict_id}/entries",
            json={"surface": "老松", "reading": "おいまつ", "category": "能楽"},
        ).json()

        # Valid update
        upd = client.patch(
            f"/api/v1/dictionary-entries/{created['id']}",
            json={
                "surface": "老松",
                "reading": "おいまつ（修正）",
                "category": "舞台",
                "match_type": "exact",
                "notes": "確認済",
            },
        )
        assert upd.status_code == 200
        body = upd.json()
        assert body["reading"] == "おいまつ（修正）"
        assert body["category"] == "舞台"
        assert body["notes"] == "確認済"

        # Blank reading rejected with 400
        bad = client.patch(
            f"/api/v1/dictionary-entries/{created['id']}",
            json={"reading": "   "},
        )
        assert bad.status_code == 400

