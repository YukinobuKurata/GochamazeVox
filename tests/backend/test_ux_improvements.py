"""Tests for {target_seconds} placeholder, JSON export open-folder registration, and server restart."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.core.config import AppPaths
from app.core.security import build_safe_filename, format_target_seconds_tag
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app
from app.services import restart_service


def _make_client(tmp_path: Path) -> TestClient:
    paths = AppPaths(user_data_dir=tmp_path / "user-data")
    app = create_app(paths=paths, engine_override=MockTTSEngineAdapter(), start_worker=False)
    return TestClient(app)


def test_format_target_seconds_tag() -> None:
    assert format_target_seconds_tag("seconds", 3.0) == "_3s"
    assert format_target_seconds_tag("seconds", 3.5) == "_3.5s"
    assert format_target_seconds_tag("seconds", 2.25) == "_2.25s"
    assert format_target_seconds_tag("seconds", 10.00) == "_10s"
    assert format_target_seconds_tag("rate", 3.5) == ""
    assert format_target_seconds_tag("seconds", None) == ""
    assert format_target_seconds_tag("seconds", 0) == ""
    assert format_target_seconds_tag("seconds", -1.5) == ""


def test_build_safe_filename_with_target_seconds_placeholder() -> None:
    fname_sec = build_safe_filename(
        "{order}_{character}{target_seconds}_{take}.wav",
        {"order": "0001", "character": "speaker_a", "take": "take001"},
        optional_variables={"target_seconds": format_target_seconds_tag("seconds", 3.5)},
    )
    assert fname_sec == "0001_speaker_a_3.5s_take001.wav"

    fname_int = build_safe_filename(
        "{order}_{character}{target_seconds}_{take}.wav",
        {"order": "0001", "character": "speaker_a", "take": "take001"},
        optional_variables={"target_seconds": format_target_seconds_tag("seconds", 4.0)},
    )
    assert fname_int == "0001_speaker_a_4s_take001.wav"

    fname_rate = build_safe_filename(
        "{order}_{character}{target_seconds}_{take}.wav",
        {"order": "0001", "character": "speaker_a", "take": "take001"},
        optional_variables={"target_seconds": format_target_seconds_tag("rate", 4.0)},
    )
    assert fname_rate == "0001_speaker_a_take001.wav"


def test_take_generation_applies_target_seconds_placeholder_from_snapshot(tmp_path: Path) -> None:
    paths = AppPaths(user_data_dir=tmp_path / "user-data")
    app = create_app(paths=paths, engine_override=MockTTSEngineAdapter(), start_worker=True)
    with TestClient(app) as client:
        client.put(
            "/api/v1/system/settings",
            json={"take_filename_template": "{order}_{character}{variant}{target_seconds}_{take}.wav"},
        )
        proj = client.post("/api/v1/projects", json={"name": "秒数タグテスト"}).json()
        char = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        client.post(
            f"/api/v1/characters/{char['id']}/presets",
            json={"name": "既定", "speaker_mode": "no_ref", "is_default": True},
        )
        dlg = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0001", "text": "テスト音声です。", "character_ids": [char["id"]]},
        ).json()
        dc_id = dlg["assignments"][0]["id"]
        client.patch(
            f"/api/v1/dialogue-characters/{dc_id}",
            json={"duration_mode": "seconds", "target_seconds": 3.5},
        )
        assert client.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc_id]}).status_code == 201
        assert client.app.state.studio.queue.wait_until_idle(10.0)

        takes = client.get(f"/api/v1/dialogue-characters/{dc_id}/takes").json()
        assert len(takes) == 1
        assert Path(takes[0]["file_path"]).name == "0001_speaker_a_3.5s_take001.wav"


def test_save_json_dialog_registers_recent_export_for_open_folder(
    tmp_path: Path, monkeypatch
) -> None:
    outside_dir = tmp_path / "external_exports"
    outside_dir.mkdir(parents=True, exist_ok=True)
    saved_json = outside_dir / "project_backup.json"

    monkeypatch.setattr(
        "app.api.routes.open_native_picker",
        lambda **_kwargs: {"cancelled": False, "paths": [str(saved_json)]},
    )
    revealed: list[Path] = []
    monkeypatch.setattr("app.api.routes.reveal_in_explorer", lambda p: revealed.append(p))

    with _make_client(tmp_path) as client:
        res_save = client.post(
            "/api/v1/system/save-json-dialog",
            json={
                "category": "projects",
                "suggested_filename": "project_backup.json",
                "payload": {"hello": "world"},
            },
        )
        assert res_save.status_code == 200
        assert Path(res_save.json()["saved_path"]) == saved_json.resolve()

        res_open = client.post(
            "/api/v1/system/open-folder",
            json={"file_path": str(saved_json)},
        )
        assert res_open.status_code == 200
        assert Path(res_open.json()["opened"]) == saved_json.resolve()
        assert revealed == [saved_json.resolve()]


def test_restart_endpoint_schedules_restart(tmp_path: Path, monkeypatch) -> None:
    called: dict[str, object] = {}

    def _fake_schedule(**kwargs):
        called.update(kwargs)
        return {"status": "restarting", "port": kwargs["port"]}

    monkeypatch.setattr("app.api.routes.schedule_server_restart", _fake_schedule)

    with _make_client(tmp_path) as client:
        res = client.post("/api/v1/system/restart")
        assert res.status_code == 200
        assert res.json()["status"] == "restarting"
        assert callable(called["on_before_exit"])
        assert str(called["pid_file"]).endswith("studio_server.pid")


def test_schedule_server_restart_spawns_detached_helper_and_runs_cleanup(
    tmp_path: Path, monkeypatch
) -> None:
    popen_mock = MagicMock()
    monkeypatch.setattr(restart_service.subprocess, "Popen", popen_mock)
    cleanup_called = []
    exit_codes = []

    res = restart_service.schedule_server_restart(
        port=8765,
        backend_dir=tmp_path,
        pid_file=tmp_path / "studio_server.pid",
        on_before_exit=lambda: cleanup_called.append(True),
        exit_delay_sec=0.05,
        exit_fn=lambda code: exit_codes.append(code),
    )
    assert res == {"status": "restarting", "port": 8765}
    popen_mock.assert_called_once()
    cmd = popen_mock.call_args.args[0]
    assert "app.services.restart_service" in cmd
    assert "--port" in cmd
    assert "8765" in cmd

    # Wait briefly for the daemon shutdown thread to invoke cleanup + exit_fn
    import time

    for _ in range(30):
        if exit_codes:
            break
        time.sleep(0.02)
    assert cleanup_called == [True]
    assert exit_codes == [0]
