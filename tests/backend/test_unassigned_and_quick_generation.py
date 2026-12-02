"""Tests for preset-free unassigned generation (B), quick generation & promotions (A),
stale app_name override, and character ID/name editing.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import APP_DISPLAY_NAME, SYSTEM_UNASSIGNED_SLUG, AppPaths
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app


def _make_client(tmp_path: Path, *, start_worker: bool = False) -> TestClient:
    repo_root = Path(__file__).resolve().parents[2]
    paths = AppPaths(repo_root=repo_root, user_data_dir=tmp_path / "ud")
    app = create_app(
        paths=paths,
        engine_override=MockTTSEngineAdapter(),
        start_worker=start_worker,
    )
    return TestClient(app)


def test_stale_app_name_overridden_and_diagnostics_dirs(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        st = client.app.state.studio
        # Simulate legacy DB storing old app_name
        with st.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (key, value_json, updated_at)
                VALUES ('main', ?, '2026-01-01T00:00:00Z')
                ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json
                """,
                (json.dumps({"app_name": "Irodori Voice Studio"}),),
            )
        diag = client.get("/api/v1/system/diagnostics").json()
        assert diag["app_name"] == APP_DISPLAY_NAME
        assert diag["app_name"] == "GochamazeVox"
        assert diag["previews_dir"].endswith("previews")
        assert diag["quick_dir"].endswith("quick")
        assert st.repo.get_app_settings()["app_name"] == "GochamazeVox"


def test_character_slug_name_edit_validation_and_system_protection(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        c1 = client.post("/api/v1/characters", json={"slug": "hero_a", "name": "キャラA"}).json()
        c2 = client.post("/api/v1/characters", json={"slug": "hero_b", "name": "キャラB"}).json()

        # Rename both slug and display name
        r_ok = client.patch(
            f"/api/v1/characters/{c1['id']}",
            json={"slug": "hero_alpha", "name": "アルファ"},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["slug"] == "hero_alpha"
        assert r_ok.json()["name"] == "アルファ"

        # Duplicate slug rejected with 400
        r_dup = client.patch(f"/api/v1/characters/{c2['id']}", json={"slug": "hero_alpha"})
        assert r_dup.status_code == 400

        # Reserved system slug rejected
        r_res = client.patch(
            f"/api/v1/characters/{c2['id']}", json={"slug": SYSTEM_UNASSIGNED_SLUG}
        )
        assert r_res.status_code == 400

        # Built-in system character is hidden by default, visible with include_system=true, and protected
        user_only = client.get("/api/v1/characters").json()
        assert all(not c.get("is_system") for c in user_only)
        all_chars = client.get("/api/v1/characters?include_system=true").json()
        sys_chars = [c for c in all_chars if c.get("is_system")]
        assert len(sys_chars) == 1
        sys_id = sys_chars[0]["id"]
        assert sys_chars[0]["slug"] == SYSTEM_UNASSIGNED_SLUG

        assert client.patch(f"/api/v1/characters/{sys_id}", json={"name": "hacked"}).status_code == 400
        assert (
            client.post(f"/api/v1/characters/{sys_id}/presets", json={"name": "p1"}).status_code
            == 400
        )


def test_unassigned_dialogue_creation_and_queue_generation(tmp_path: Path) -> None:
    with _make_client(tmp_path, start_worker=True) as client:
        proj = client.post("/api/v1/projects", json={"name": "フリー生成テスト"}).json()
        user_char = client.post(
            "/api/v1/characters", json={"slug": "speaker_a", "name": "話者A"}
        ).json()
        all_chars = client.get("/api/v1/characters?include_system=true").json()
        sys_char = next(c for c in all_chars if c.get("is_system"))

        # 1) Empty character_ids + assign_unassigned_if_empty -> auto assigns built-in unassigned slot
        d1 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={
                "text": "プリセットなしで生成するテストです。",
                "character_ids": [],
                "assign_unassigned_if_empty": True,
                "initial_caption": "落ち着いた男性ナレーター",
            },
        ).json()
        assert len(d1["assignments"]) == 1
        dc_unassigned = d1["assignments"][0]
        assert dc_unassigned["character_id"] == sys_char["id"]

        # 2) Combined assignment (regular character + unassigned slot together)
        d2 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={
                "text": "併用テスト",
                "character_ids": [user_char["id"], sys_char["id"]],
            },
        ).json()
        assert len(d2["assignments"]) == 2

        # Enqueue unassigned assignment and wait for mock worker completion
        enq = client.post(
            "/api/v1/jobs/enqueue",
            json={"dialogue_character_ids": [dc_unassigned["id"]], "num_candidates": 1},
        )
        assert enq.status_code == 201
        job_id = enq.json()["enqueued"][0]["id"]

        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            jobs = client.get("/api/v1/jobs").json()["jobs"]
            job = next(j for j in jobs if j["id"] == job_id)
            if job["status"] == "completed":
                break
            time.sleep(0.05)
        assert job["status"] == "completed"
        assert job["snapshot"]["no_ref"] is True
        assert job["snapshot"]["caption"] == "落ち着いた男性ナレーター"

        takes = client.get(f"/api/v1/dialogue-characters/{dc_unassigned['id']}/takes").json()
        assert len(takes) == 1
        assert "unassigned" in Path(takes[0]["file_path"]).name


def test_quick_synthesize_history_promotions_and_cache_safety(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        proj = client.post("/api/v1/projects", json={"name": "昇格先プロジェクト"}).json()

        # 1) Synthesize without caption (text only) and with caption
        r1 = client.post(
            "/api/v1/quick/synthesize",
            json={"text": "こんにちは、クイック生成です。"},
        )
        assert r1.status_code == 201
        rec1 = r1.json()["record"]
        wav1 = Path(rec1["file_path"])
        assert wav1.is_file()
        assert wav1.parent.name == "quick"
        assert rec1["caption"] is None

        r2 = client.post(
            "/api/v1/quick/synthesize",
            json={"text": "感情テスト", "caption": "明るく元気に", "seed": 12345},
        )
        assert r2.status_code == 201
        rec2 = r2.json()["record"]
        assert rec2["caption"] == "明るく元気に"
        assert rec2["used_seed"] == 12345

        # History lists both
        hist = client.get("/api/v1/quick/history").json()
        assert len(hist["items"]) == 2
        assert Path(hist["quick_dir"]).name == "quick"

        # Cache cleanup must NOT delete outputs/quick WAVs
        cleanup = client.post(
            "/api/v1/system/cleanup-cache",
            json={"previews": True, "waveforms": True, "orphan_tmp": True},
        )
        assert cleanup.status_code == 200
        assert wav1.is_file()

        # 2) Promote to project as Dialogue + Take 1 using a template with optional placeholders & {text}
        r_cfg = client.put(
            "/api/v1/system/settings",
            json={
                "take_filename_template": (
                    "{YYMMDD}_{project_id}_{order}_{take}_{character}"
                    "{Speaker Inversion}{LoRA}_{text}{variant}{target_seconds}.wav"
                )
            },
        )
        assert r_cfg.status_code == 200
        p_res = client.post(
            f"/api/v1/quick/{rec2['id']}/promote-to-project",
            json={"project_id": proj["id"]},
        )
        assert p_res.status_code == 201
        p_body = p_res.json()
        assert p_body["take"]["take_number"] == 1
        take_path = Path(p_body["take"]["file_path"])
        assert take_path.is_file()
        assert p_body["take"]["file_path"] != rec2["file_path"]  # non-destructive copy
        assert "感情テスト" in take_path.name
        assert "_unassigned_" in take_path.name
        assert "scene_cut" not in take_path.name

        # 3) Promote to reference + create new character
        ref_res = client.post(
            f"/api/v1/quick/{rec1['id']}/promote-to-reference",
            json={"new_character_slug": "quick_voice", "new_character_name": "クイック発掘キャラ"},
        )
        assert ref_res.status_code == 201
        ref_body = ref_res.json()
        assert ref_body["created_character"]["slug"] == "quick_voice"
        assert ref_body["updated_preset"]["speaker_mode"] == "ref_wav"
        assert len(ref_body["updated_preset"]["ref_audio_paths"]) == 1
        assert Path(ref_body["asset"]["file_path"]).is_file()
