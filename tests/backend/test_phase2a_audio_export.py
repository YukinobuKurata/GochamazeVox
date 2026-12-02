"""Tests for Phase 2A: batch adopted-audio export & CSV/JSON manifest generation."""
from __future__ import annotations

import csv
import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import AppPaths
from app.core.security import format_local_yymmdd
from app.domain.lora_compat import write_tiny_lora_adapter, write_tiny_speaker_inversion
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    paths = AppPaths(user_data_dir=tmp_path / "user-data")
    app = create_app(paths=paths, engine_override=MockTTSEngineAdapter(), start_worker=True)
    return TestClient(app)


def test_audio_export_adopted_only_vs_latest_and_manifests(tmp_path: Path) -> None:
    si_path = write_tiny_speaker_inversion(tmp_path / "assets" / "speaker_a.speaker.safetensors", speaker_dim=768)
    lora_dir = write_tiny_lora_adapter(tmp_path / "assets" / "speaker_a_lora", model_dim=1280)

    with _make_client(tmp_path) as client:
        client.put(
            "/api/v1/system/settings",
            json={
                "export_filename_template": "{YYMMDD}_{order}_{character}{Speaker Inversion}{LoRA}.wav",
                "allowed_asset_roots": [str((tmp_path / "assets").resolve())],
            },
        )
        proj = client.post("/api/v1/projects", json={"name": "能舞台エクスポート"}).json()
        c_sp_a = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        c_sp_c = client.post("/api/v1/characters", json={"slug": "speaker_c", "name": "苔椿キャラクターC"}).json()

        # Configure speaker_a with Small SI + LoRA ON; speaker_c with no_ref + no LoRA
        client.patch(
            f"/api/v1/presets/{c_sp_a['presets'][0]['id']}",
            json={
                "base_model": "Aratako/Irodori-TTS-v4.1-Small",
                "speaker_mode": "ref_embed",
                "speaker_inversion_path": str(si_path),
                "lora_enabled": True,
                "lora_adapter_path": str(lora_dir),
            },
        )
        client.patch(
            f"/api/v1/presets/{c_sp_c['presets'][0]['id']}",
            json={"base_model": "Aratako/Irodori-TTS-v4.1-Small", "speaker_mode": "no_ref", "lora_enabled": False},
        )

        # Create 2 dialogues (dlg1 has inline ruby!)
        d1 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={
                "external_id": "0010",
                "text": "能舞台の|老松《おいまつ》だよ",
                "category": "解説",
                "character_ids": [c_sp_a["id"]],
            },
        ).json()
        d2 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={
                "external_id": "0020",
                "text": "すごいですね！",
                "category": "相づち",
                "character_ids": [c_sp_c["id"]],
            },
        ).json()
        dc1 = d1["assignments"][0]["id"]
        dc2 = d2["assignments"][0]["id"]

        # Generate both
        assert (
            client.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc1, dc2]}).status_code
            == 201
        )
        assert client.app.state.studio.queue.wait_until_idle(10.0)

        # Adopt ONLY dc1 (leave dc2 unadopted)
        t1 = client.get(f"/api/v1/dialogue-characters/{dc1}/takes").json()[0]
        assert client.post(f"/api/v1/dialogue-characters/{dc1}/adopt/{t1['id']}").status_code == 200

        # 1. Preview adopted_only -> 1 export, 1 skipped
        prev = client.post(
            f"/api/v1/projects/{proj['id']}/export-audio/preview",
            json={"selection_mode": "adopted_only"},
        )
        assert prev.status_code == 200
        pb = prev.json()
        expected_yymmdd = format_local_yymmdd()
        assert pb["export_count"] == 1
        assert pb["skipped_count"] == 1
        assert pb["items"][0]["output_filename"] == f"{expected_yymmdd}_0001_speaker_a_SI_LoRA.wav"

        # 2. Execute adopted_or_latest -> both exported with manifest.json & manifest.csv
        custom_out = tmp_path / "custom_audio_export"
        exec_res = client.post(
            f"/api/v1/projects/{proj['id']}/export-audio",
            json={
                "selection_mode": "adopted_or_latest",
                "output_dir": str(custom_out),
                "include_json_manifest": True,
                "include_csv_manifest": True,
            },
        )
        assert exec_res.status_code == 200
        eb = exec_res.json()
        assert eb["exported_count"] == 2
        assert eb["skipped_count"] == 0
        assert eb["verified"] is True
        assert eb["verify_errors"] == []

        f1 = custom_out / f"{expected_yymmdd}_0001_speaker_a_SI_LoRA.wav"
        f2 = custom_out / f"{expected_yymmdd}_0002_speaker_c.wav"
        assert f1.is_file()
        assert f2.is_file()
        # Original Take file must stay untouched
        assert Path(t1["file_path"]).is_file()

        # Verify manifest.json
        mj = json.loads((custom_out / "manifest.json").read_text(encoding="utf-8"))
        assert mj["export_type"] == "irodori_audio_manifest"
        assert mj["schema_version"] == 1
        assert mj["verified"] is True
        assert len(mj["items"]) == 2
        assert mj["items"][0]["subtitle_text"] == "能舞台の老松だよ"
        assert mj["items"][0]["text"] == "能舞台の|老松《おいまつ》だよ"
        assert mj["items"][0]["is_adopted"] is True
        assert mj["items"][1]["is_adopted"] is False

        # Verify manifest.csv has UTF-8 BOM and 2 rows
        raw_csv = (custom_out / "manifest.csv").read_bytes()
        assert raw_csv.startswith(b"\xef\xbb\xbf")
        rows = list(csv.DictReader(raw_csv.decode("utf-8-sig").splitlines()))
        assert len(rows) == 2
        assert rows[0]["relative_audio_path"] == f"{expected_yymmdd}_0001_speaker_a_SI_LoRA.wav"
        assert rows[0]["subtitle_text"] == "能舞台の老松だよ"
        assert rows[1]["relative_audio_path"] == f"{expected_yymmdd}_0002_speaker_c.wav"
