"""Tests for Phase 1.15: project duplication, YYMMDD_{project_id[:8]} output subfolders, and Windows shortcuts."""
from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.config import AppPaths
from app.core.security import format_local_yymmdd
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app
from app.services.shortcut_service import PROJECTS_EXPORT_SHORTCUT_NAME


def _make_client(tmp_path: Path) -> TestClient:
    paths = AppPaths(user_data_dir=tmp_path / "user-data")
    app = create_app(paths=paths, engine_override=MockTTSEngineAdapter(), start_worker=True)
    return TestClient(app)


def test_duplicate_project_copies_dialogues_ruby_and_overrides_without_takes(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        proj = client.post("/api/v1/projects", json={"name": "能舞台テスト"}).json()
        char = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        dlg = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={
                "external_id": "0001",
                "text": "能舞台の|老松《おいまつ》だよ",
                "character_ids": [char["id"]],
            },
        ).json()
        dc_id = dlg["assignments"][0]["id"]
        client.post(
            f"/api/v1/dialogue-characters/{dc_id}/reading-override",
            json={"surface": "鏡板", "reading": "かがみいた", "scope": "dialogue_character"},
        )
        # Generate a take on the original project
        assert client.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc_id]}).status_code == 201
        assert client.app.state.studio.queue.wait_until_idle(10.0)

        # Duplicate with custom name
        dup = client.post(
            f"/api/v1/projects/{proj['id']}/duplicate",
            json={"name": "能舞台テスト_複製版"},
        )
        assert dup.status_code == 201
        dup_body = dup.json()
        new_proj = dup_body["project"]
        assert new_proj["id"] != proj["id"]
        assert new_proj["name"] == "能舞台テスト_複製版"
        assert dup_body["imported_dialogues"] == 1
        assert dup_body["imported_assignments"] == 1

        # Verify copied dialogue preserves ruby text and starts with 0 takes
        new_dlgs = client.get(f"/api/v1/projects/{new_proj['id']}/dialogues").json()
        assert len(new_dlgs) == 1
        assert new_dlgs[0]["text"] == "能舞台の|老松《おいまつ》だよ"
        assert new_dlgs[0]["assignments"][0]["take_count"] == 0

        # Nonexistent project -> 404; blank name -> 400
        assert client.post("/api/v1/projects/no-such-proj/duplicate", json={}).status_code == 404
        assert client.post(f"/api/v1/projects/{proj['id']}/duplicate", json={"name": "   "}).status_code == 400


def test_take_saved_in_yymmdd_project_subfolder_with_projects_shortcuts(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        proj = client.post("/api/v1/projects", json={"name": "サブフォルダテスト"}).json()
        char = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        dlg = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0001", "text": "テストです", "character_ids": [char["id"]]},
        ).json()
        dc_id = dlg["assignments"][0]["id"]

        expected_yymmdd = format_local_yymmdd()
        expected_sub = f"{expected_yymmdd}_{proj['id'][:8]}"

        assert client.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc_id]}).status_code == 201
        assert client.app.state.studio.queue.wait_until_idle(10.0)

        takes = client.get(f"/api/v1/dialogue-characters/{dc_id}/takes").json()
        assert len(takes) == 1
        take_path = Path(takes[0]["file_path"])
        assert take_path.is_file()
        assert take_path.parent.name == expected_sub
        assert take_path.parent.parent.name == proj["id"]

        if os.name == "nt":
            proj_dir = take_path.parent.parent
            sub_dir = take_path.parent
            assert (proj_dir / PROJECTS_EXPORT_SHORTCUT_NAME).is_file()
            assert (sub_dir / PROJECTS_EXPORT_SHORTCUT_NAME).is_file()
            assert (tmp_path / "user-data" / "exports" / "projects").is_dir()


def test_open_output_folder_creates_shortcut_and_reports_empty(tmp_path: Path) -> None:
    with patch("app.api.routes.reveal_in_explorer"), _make_client(tmp_path) as client:
        proj = client.post("/api/v1/projects", json={"name": "空フォルダショートカット"}).json()
        res = client.post(f"/api/v1/projects/{proj['id']}/open-output-folder")
        assert res.status_code == 200
        body = res.json()
        assert body["created"] is True
        assert body["is_empty"] is True
        opened_dir = Path(body["opened"])
        if os.name == "nt":
            assert (opened_dir / PROJECTS_EXPORT_SHORTCUT_NAME).is_file()
