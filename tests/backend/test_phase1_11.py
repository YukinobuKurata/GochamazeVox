"""Tests for Phase 1.11: native JSON save/open dialogs, dictionary export/import, and conditional placeholders."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.config import FILENAME_PLACEHOLDERS, AppPaths
from app.core.security import build_safe_filename
from app.domain.lora_compat import write_tiny_lora_adapter, write_tiny_speaker_inversion
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    paths = AppPaths(user_data_dir=tmp_path / "user-data")
    app = create_app(paths=paths, engine_override=MockTTSEngineAdapter(), start_worker=True)
    return TestClient(app)


def test_conditional_placeholders_si_and_lora_formatting() -> None:
    tokens = {p["token"]: p for p in FILENAME_PLACEHOLDERS}
    assert "{Speaker Inversion}" in tokens
    assert "{LoRA}" in tokens
    assert tokens["{Speaker Inversion}"]["example"] == "_SI"
    assert tokens["{LoRA}"]["example"] == "_LoRA"
    assert set(tokens["{Speaker Inversion}"]["targets"]) == {"take", "export"}
    assert set(tokens["{LoRA}"]["targets"]) == {"take", "export"}

    base_vars = {
        "YYMMDD": "261130",
        "order": "0001",
        "character": "speaker_a",
        "take": "take001",
    }
    tpl = "{YYMMDD}_{order}_{character}{Speaker Inversion}{LoRA}_{take}.wav"

    # 1. Both OFF -> neither inserted, no fallback name!
    assert (
        build_safe_filename(tpl, base_vars, optional_variables={"Speaker Inversion": "", "LoRA": ""})
        == "261130_0001_speaker_a_take001.wav"
    )
    # 2. SI only
    assert (
        build_safe_filename(tpl, base_vars, optional_variables={"Speaker Inversion": "_SI", "LoRA": ""})
        == "261130_0001_speaker_a_SI_take001.wav"
    )
    # 3. LoRA only
    assert (
        build_safe_filename(tpl, base_vars, optional_variables={"Speaker Inversion": "", "LoRA": "_LoRA"})
        == "261130_0001_speaker_a_LoRA_take001.wav"
    )
    # 4. Both ON
    assert (
        build_safe_filename(tpl, base_vars, optional_variables={"Speaker Inversion": "_SI", "LoRA": "_LoRA"})
        == "261130_0001_speaker_a_SI_LoRA_take001.wav"
    )
    # 5. Lowercase alias tolerance
    assert (
        build_safe_filename(
            "{order}_{character}{speaker inversion}{lora}.wav",
            base_vars,
            optional_variables={"Speaker Inversion": "_SI", "LoRA": "_LoRA"},
        )
        == "0001_speaker_a_SI_LoRA.wav"
    )


def test_take_generation_applies_conditional_si_and_lora_placeholders(tmp_path: Path) -> None:
    # Create valid Small SI (speaker_dim=768) and Small LoRA (model_dim=1280)
    si_path = write_tiny_speaker_inversion(tmp_path / "assets" / "speaker_a.speaker.safetensors", speaker_dim=768)
    lora_dir = write_tiny_lora_adapter(tmp_path / "assets" / "speaker_a_lora", model_dim=1280)

    with _make_client(tmp_path) as client:
        client.put(
            "/api/v1/system/settings",
            json={
                "take_filename_template": "{order}_{character}{Speaker Inversion}{LoRA}_{take}.wav",
                "allowed_asset_roots": [str((tmp_path / "assets").resolve())],
            },
        )
        proj = client.post("/api/v1/projects", json={"name": "条件プレースホルダーテスト"}).json()
        char = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        preset_id = char["presets"][0]["id"]
        dlg = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0001", "text": "テスト", "character_ids": [char["id"]]},
        ).json()
        dc_id = dlg["assignments"][0]["id"]

        # Case 1: no_ref + no LoRA -> neither _SI nor _LoRA
        client.patch(
            f"/api/v1/presets/{preset_id}",
            json={
                "base_model": "Aratako/Irodori-TTS-v4.1-Small",
                "speaker_mode": "no_ref",
                "lora_enabled": False,
                "lora_adapter_path": str(lora_dir),
            },
        )
        assert client.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc_id]}).status_code == 201
        assert client.app.state.studio.queue.wait_until_idle(10.0)

        # Case 2: speaker_inversion (speaker_mode='ref_embed') + LoRA ON -> both _SI and _LoRA
        patch_res = client.patch(
            f"/api/v1/presets/{preset_id}",
            json={
                "base_model": "Aratako/Irodori-TTS-v4.1-Small",
                "speaker_mode": "ref_embed",
                "speaker_inversion_path": str(si_path),
                "lora_enabled": True,
                "lora_adapter_path": str(lora_dir),
            },
        )
        assert patch_res.status_code == 200
        assert client.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc_id]}).status_code == 201
        assert client.app.state.studio.queue.wait_until_idle(10.0)

        # Case 3: speaker_inversion + one-shot use_lora=False -> _SI only
        assert (
            client.post(
                "/api/v1/jobs/enqueue",
                json={"dialogue_character_ids": [dc_id], "use_lora": False},
            ).status_code
            == 201
        )
        assert client.app.state.studio.queue.wait_until_idle(10.0)

        takes = client.get(f"/api/v1/dialogue-characters/{dc_id}/takes").json()
        by_num = {t["take_number"]: Path(t["file_path"]).name for t in takes}
        assert by_num[1] == "0001_speaker_a_take001.wav"
        assert by_num[2] == "0001_speaker_a_SI_LoRA_take002.wav"
        assert by_num[3] == "0001_speaker_a_SI_take003.wav"


def test_dictionary_export_and_import_modes(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        dicts = client.get("/api/v1/dictionaries").json()
        global_id = dicts[0]["id"]
        client.post(
            f"/api/v1/dictionaries/{global_id}/entries",
            json={"surface": "老松", "reading": "おいまつ", "category": "能楽"},
        )
        client.post(
            f"/api/v1/dictionaries/{global_id}/entries",
            json={"surface": "鏡板", "reading": "かがみいた", "category": "能楽"},
        )

        # Export single dictionary
        exp = client.get(f"/api/v1/dictionaries/{global_id}/export")
        assert exp.status_code == 200
        payload = exp.json()
        assert payload["export_type"] == "irodori_dictionary"
        assert payload["schema_version"] == 1
        assert len(payload["dictionaries"]) == 1
        assert len(payload["dictionaries"][0]["entries"]) == 2

        # Modify payload: change reading of 老松, add 新規語
        payload["dictionaries"][0]["entries"][0]["reading"] = "ろうしょう"
        payload["dictionaries"][0]["entries"].append(
            {"surface": "橋掛かり", "reading": "はしがかり", "category": "能楽", "match_type": "exact"}
        )

        # Mode 1: merge_skip -> adds 橋掛かり, skips 老松 & 鏡板
        res_skip = client.post(
            "/api/v1/dictionaries/import",
            json={"payload": payload, "target_dictionary_id": global_id, "mode": "merge_skip"},
        )
        assert res_skip.status_code == 201
        assert res_skip.json()["added_entries"] == 1
        assert res_skip.json()["skipped_entries"] == 2
        entries_after_skip = {
            e["surface"]: e["reading"]
            for e in client.get(f"/api/v1/dictionaries/{global_id}/entries").json()
        }
        assert entries_after_skip["老松"] == "おいまつ"
        assert entries_after_skip["橋掛かり"] == "はしがかり"

        # Mode 2: merge_overwrite -> updates 老松 to ろうしょう
        res_ow = client.post(
            "/api/v1/dictionaries/import",
            json={"payload": payload, "target_dictionary_id": global_id, "mode": "merge_overwrite"},
        )
        assert res_ow.status_code == 201
        assert res_ow.json()["updated_entries"] == 3
        entries_after_ow = {
            e["surface"]: e["reading"]
            for e in client.get(f"/api/v1/dictionaries/{global_id}/entries").json()
        }
        assert entries_after_ow["老松"] == "ろうしょう"

        # Mode 3: create_new -> creates separate dictionary
        res_new = client.post(
            "/api/v1/dictionaries/import",
            json={"payload": payload, "mode": "create_new"},
        )
        assert res_new.status_code == 201
        assert res_new.json()["added_entries"] == 3
        assert len(client.get("/api/v1/dictionaries").json()) >= 2

        # Export all dictionaries
        exp_all = client.get("/api/v1/dictionaries/export")
        assert exp_all.status_code == 200
        assert len(exp_all.json()["dictionaries"]) >= 2


def test_native_json_save_and_open_dialog_defaults_to_exports_subdir(tmp_path: Path) -> None:
    expected_dir = (tmp_path / "user-data" / "exports" / "projects").resolve()
    saved_file = expected_dir / "sample.irodori-project.json"

    with (
        patch("app.api.routes.open_native_picker") as picker_mock,
        _make_client(tmp_path) as client,
    ):
        picker_mock.return_value = {"cancelled": False, "paths": [str(saved_file)]}
        res_save = client.post(
            "/api/v1/system/save-json-dialog",
            json={
                "category": "projects",
                "suggested_filename": "sample.irodori-project.json",
                "payload": {"export_type": "irodori_project", "hello": "日本語テスト"},
            },
        )
        assert res_save.status_code == 200
        assert res_save.json()["cancelled"] is False
        assert Path(res_save.json()["saved_path"]) == saved_file
        assert saved_file.is_file()
        assert expected_dir.is_dir()
        call_kwargs = picker_mock.call_args.kwargs
        assert Path(call_kwargs["initial_dir"]).resolve() == expected_dir
        assert call_kwargs["kind"] == "save_json"

        # Now open it back via open-json-dialog
        res_open = client.post(
            "/api/v1/system/open-json-dialog",
            json={"category": "projects"},
        )
        assert res_open.status_code == 200
        body = res_open.json()
        assert body["cancelled"] is False
        assert body["filename"] == "sample.irodori-project.json"
        assert body["payload"]["hello"] == "日本語テスト"


def test_text_placeholder_excerpt_and_take_export_filenames(tmp_path: Path) -> None:
    """Verify {text} (default 30 chars) and {text:N} work in both Take naming and Adopted Audio export."""
    # Unit-level check on build_safe_filename with newlines, forbidden chars, and 30-char default truncation
    long_text = "あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめも"
    assert (
        build_safe_filename(
            "{order}_{character}_{text}.wav",
            {"order": "0010", "character": "speaker_b", "text": long_text},
        )
        == f"0010_speaker_b_{long_text[:30]}.wav"
    )
    assert (
        build_safe_filename(
            "{order}_{character}_{text:7}.wav",
            {"order": "0010", "character": "speaker_b", "text": "逆にハイセンス?:/\n続き"},
        )
        == "0010_speaker_b_逆にハイセンス.wav"
    )

    # Integration check: Take generation + Adopted Audio export with ruby stripping
    with _make_client(tmp_path) as client:
        client.put(
            "/api/v1/system/settings",
            json={
                "take_filename_template": "{order}_{take}_{character}_{text}.wav",
                "export_filename_template": "{order}_{character}_{text:10}.wav",
            },
        )
        proj = client.post("/api/v1/projects", json={"name": "TextPlaceholderProj"}).json()
        char = client.post("/api/v1/characters", json={"slug": "speaker_b", "name": "餅草キャラクターB"}).json()
        dlg = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={
                "text": "逆に|ハイセンス《はいせんす》だね！\nすごいよ",
                "character_ids": [char["id"]],
            },
        ).json()
        dc_id = dlg["assignments"][0]["id"]
        assert client.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc_id]}).status_code == 201
        assert client.app.state.studio.queue.wait_until_idle(10.0)

        takes = client.get(f"/api/v1/dialogue-characters/{dc_id}/takes").json()
        assert len(takes) == 1
        take_name = Path(takes[0]["file_path"]).name
        assert take_name == "0001_take001_speaker_b_逆にハイセンスだね！ すごいよ.wav"

        prev = client.post(
            f"/api/v1/projects/{proj['id']}/export-audio/preview",
            json={"selection_mode": "adopted_or_latest"},
        ).json()
        assert prev["items"][0]["output_filename"] == "0001_speaker_b_逆にハイセンスだね！.wav"
