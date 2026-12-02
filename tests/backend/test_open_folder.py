"""Tests for Explorer open-folder endpoints, playable_file_path, and {YYMMDD} filename placeholder."""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.config import FILENAME_PLACEHOLDERS, AppPaths
from app.core.security import build_safe_filename, format_local_yymmdd
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    paths = AppPaths(user_data_dir=tmp_path / "user-data")
    app = create_app(paths=paths, engine_override=MockTTSEngineAdapter(), start_worker=True)
    return TestClient(app)


def test_yymmdd_placeholder_definition_and_formatting() -> None:
    entry = next((p for p in FILENAME_PLACEHOLDERS if p["token"] == "{YYMMDD}"), None)
    assert entry is not None
    assert "take" in entry["targets"]
    assert "export" in entry["targets"]

    fixed_dt = datetime(2026, 11, 30, 15, 20, 0)
    assert format_local_yymmdd(fixed_dt) == "261130"

    vars_map = {
        "YYMMDD": "261130",
        "order": "0001",
        "character": "speaker_a",
        "take": "take001",
    }
    assert (
        build_safe_filename("{YYMMDD}_{order}_{character}_{take}.wav", vars_map)
        == "261130_0001_speaker_a_take001.wav"
    )
    # Lowercase typo alias should still expand cleanly
    assert (
        build_safe_filename("{yymmdd}_{order}_{character}.wav", vars_map)
        == "261130_0001_speaker_a.wav"
    )


def test_take_generation_with_yymmdd_and_playable_file_path_priority(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        client.put(
            "/api/v1/system/settings",
            json={"take_filename_template": "{YYMMDD}_{order}_{character}_{take}.wav"},
        )
        proj = client.post("/api/v1/projects", json={"name": "日付テスト"}).json()
        char = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        dlg = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0001", "text": "テストです", "character_ids": [char["id"]]},
        ).json()
        dc_id = dlg["assignments"][0]["id"]

        # Before generation: playable_file_path is None
        rows0 = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        assert rows0[0]["assignments"][0]["playable_file_path"] is None

        # Generate Take 1 and Take 2
        expected_yymmdd = format_local_yymmdd()
        assert (
            client.post(
                "/api/v1/jobs/enqueue",
                json={"dialogue_character_ids": [dc_id], "num_candidates": 2},
            ).status_code
            == 201
        )
        assert client.app.state.studio.queue.wait_until_idle(10.0)

        takes = client.get(f"/api/v1/dialogue-characters/{dc_id}/takes").json()
        assert len(takes) == 2
        take_by_num = {t["take_number"]: t for t in takes}
        assert Path(take_by_num[1]["file_path"]).name == f"{expected_yymmdd}_0001_speaker_a_take001.wav"
        assert Path(take_by_num[2]["file_path"]).name == f"{expected_yymmdd}_0001_speaker_a_take002.wav"

        # Unadopted: playable_file_path points to latest take (take 2)
        rows1 = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        assert rows1[0]["assignments"][0]["playable_file_path"] == take_by_num[2]["file_path"]

        # Adopt take 1: playable_file_path switches to take 1
        assert (
            client.post(
                f"/api/v1/dialogue-characters/{dc_id}/adopt/{take_by_num[1]['id']}"
            ).status_code
            == 200
        )
        rows2 = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        assert rows2[0]["assignments"][0]["playable_file_path"] == take_by_num[1]["file_path"]


def test_open_folder_and_project_output_folder_endpoints(tmp_path: Path) -> None:
    with patch("app.api.routes.reveal_in_explorer") as reveal_mock, _make_client(tmp_path) as client:
        proj = client.post("/api/v1/projects", json={"name": "フォルダテスト"}).json()

        # Project output folder (empty project -> auto-created & opened)
        res_empty = client.post(f"/api/v1/projects/{proj['id']}/open-output-folder")
        assert res_empty.status_code == 200
        body_empty = res_empty.json()
        opened_dir = Path(body_empty["opened"])
        assert opened_dir.is_dir()
        assert body_empty["created"] is True
        assert body_empty["is_empty"] is True
        if os.name == "nt":
            assert reveal_mock.call_count >= 1

        # Second call -> already exists
        res_again = client.post(f"/api/v1/projects/{proj['id']}/open-output-folder")
        assert res_again.status_code == 200
        assert res_again.json()["created"] is False

        # Nonexistent project -> 404
        assert client.post("/api/v1/projects/no-such-project/open-output-folder").status_code == 404

        # Existing file -> opens selecting file
        sample_wav = opened_dir / "sample.wav"
        sample_wav.write_bytes(b"RIFF")
        res_file = client.post("/api/v1/system/open-folder", json={"file_path": str(sample_wav)})
        assert res_file.status_code == 200
        assert res_file.json()["opened"] == str(sample_wav.resolve())
        assert res_file.json()["fallback_to_parent"] is False

        # Missing file whose parent dir exists inside allowed roots -> parent fallback
        missing_wav = opened_dir / "moved_away.wav"
        res_fallback = client.post("/api/v1/system/open-folder", json={"file_path": str(missing_wav)})
        assert res_fallback.status_code == 200
        fb = res_fallback.json()
        assert fb["fallback_to_parent"] is True
        assert fb["opened"] == str(opened_dir.resolve())
        assert fb["missing_file"] == str(missing_wav.resolve())

        # Outside allowed roots -> 403
        outside = tmp_path / "outside_secret.txt"
        outside.write_text("nope", encoding="utf-8")
        res_denied = client.post("/api/v1/system/open-folder", json={"file_path": str(outside)})
        assert res_denied.status_code == 403
