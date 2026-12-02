"""Phase 3A tests: target_seconds extreme-value warnings, DB migration 004, FFmpeg atempo AudioVariants, adoption, and export manifest."""
from __future__ import annotations

import csv
import json
import shutil
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import AppPaths
from app.db.database import Database
from app.db.migrations import MIGRATIONS, run_migrations
from app.domain.config_resolver import resolve_effective_config
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app
from app.services.audio_service import (
    compute_expected_duration_ms,
    format_speed_tag,
    validate_post_speed,
)

HAS_FFMPEG = shutil.which("ffmpeg") is not None


def _make_client(tmp_path: Path) -> TestClient:
    paths = AppPaths(user_data_dir=tmp_path / "user-data")
    app = create_app(paths=paths, engine_override=MockTTSEngineAdapter(), start_worker=True)
    return TestClient(app)


def test_migration_004_forward_compatible_from_v3(tmp_path: Path) -> None:
    """Existing v0.2.2 (schema v3) SQLite DB upgrades cleanly to v4."""
    db_path = tmp_path / "upgrade.db"
    db = Database(db_path)
    # Apply migrations 1..3 only
    with db.transaction() as conn:
        conn.execute(
            "CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"
        )
        for ver, name, fn in MIGRATIONS[:3]:
            fn(conn)
            conn.execute(
                "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, '2026-11-30T00:00:00Z')",
                (ver, name),
            )

    applied = run_migrations(db)
    assert 4 in applied

    conn = sqlite3.connect(str(db_path))
    try:
        var_cols = {r[1] for r in conn.execute("PRAGMA table_info(audio_variants)").fetchall()}
        dc_cols = {r[1] for r in conn.execute("PRAGMA table_info(dialogue_characters)").fetchall()}
        assert "variant_number" in var_cols
        assert "issue_tags_json" in var_cols
        assert "staleness_ack_json" in dc_cols
    finally:
        conn.close()


def test_target_seconds_text_length_extreme_warnings() -> None:
    base_kwargs = {
        "app_settings": {"default_base_model": "Aratako/Irodori-TTS-v4.1-Small"},
        "project_defaults": {},
        "preset": {"speaker_mode": "no_ref", "base_caption": ""},
        "dictionary_rules": [],
    }

    # Normal duration (~6 chars/sec) -> no warning
    normal = resolve_effective_config(
        **base_kwargs,
        dialogue={"text": "今日は能舞台について解説します。"},  # 15 spoken chars
        dialogue_character={"duration_mode": "seconds", "target_seconds": 2.5},
    )
    assert normal.duration_mode == "seconds"
    assert normal.seconds == 2.5
    assert normal.duration_scale == 1.0
    assert not normal.errors
    assert not normal.warnings

    # Too short for text length (>14 chars/sec) -> warning about skipping/cutoff
    too_short = resolve_effective_config(
        **base_kwargs,
        dialogue={"text": "今日は日本の伝統芸能である能舞台の建築構造について詳しく解説します。"},
        dialogue_character={"duration_mode": "seconds", "target_seconds": 1.0},
    )
    assert any("短いため" in w for w in too_short.warnings)

    # Too long for text length (<1.8 chars/sec) -> warning about repetition/silence
    too_long = resolve_effective_config(
        **base_kwargs,
        dialogue={"text": "こんにちは。"},  # 5 chars
        dialogue_character={"duration_mode": "seconds", "target_seconds": 8.0},
    )
    assert any("長すぎるため" in w for w in too_long.warnings)


def test_post_speed_validation_and_helpers() -> None:
    assert format_speed_tag(1.15) == "speed115"
    assert format_speed_tag(0.8) == "speed080"
    assert compute_expected_duration_ms(4000, 1.25) == 3200

    sp, warns = validate_post_speed(1.2)
    assert sp == 1.2
    assert warns == []

    sp_ext, warns_ext = validate_post_speed(2.2)
    assert sp_ext == 2.2
    assert len(warns_ext) == 1

    with pytest.raises(ValueError):
        validate_post_speed(1.0)
    with pytest.raises(ValueError):
        validate_post_speed(0.1)


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg is not available on PATH")
def test_ffmpeg_speed_variant_lifecycle_adoption_batch_and_export(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        # Setup character, preset with target_seconds, project, 2 dialogues
        char = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        preset_id = char["presets"][0]["id"]
        upd_preset = client.patch(
            f"/api/v1/presets/{preset_id}",
            json={"duration_mode": "seconds", "target_seconds": 2.4},
        )
        assert upd_preset.status_code == 200
        assert upd_preset.json()["duration_mode"] == "seconds"
        assert upd_preset.json()["target_seconds"] == 2.4

        proj = client.post("/api/v1/projects", json={"name": "Phase3Aテスト"}).json()
        d1 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0001", "text": "今日は能舞台を解説します。", "character_ids": [char["id"]]},
        ).json()
        d2 = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0002", "text": "なるほど、面白いですね。", "character_ids": [char["id"]]},
        ).json()
        dc1_id = d1["assignments"][0]["id"]
        dc2_id = d2["assignments"][0]["id"]

        # Verify effective config inherits preset's seconds mode when dc.duration_mode is None
        eff = client.get(f"/api/v1/dialogue-characters/{dc1_id}/effective-config").json()
        assert eff["duration_mode"] == "seconds"
        assert eff["seconds"] == 2.4

        # Generate Takes via mock engine
        enq = client.post(
            "/api/v1/jobs/enqueue",
            json={"dialogue_character_ids": [dc1_id, dc2_id]},
        )
        assert enq.status_code == 201
        assert client.app.state.studio.queue.wait_until_idle(timeout_sec=10.0)

        takes1 = client.get(f"/api/v1/dialogue-characters/{dc1_id}/takes").json()
        assert len(takes1) == 1
        take1 = takes1[0]
        orig_take_path = Path(take1["file_path"])
        orig_take_bytes = orig_take_path.read_bytes()

        # Create FFmpeg atempo speed variant (1.25x) from Take 1 and adopt it
        v_res = client.post(
            f"/api/v1/takes/{take1['id']}/variants/speed",
            json={"post_speed": 1.25, "notes": "少し早口に調整", "adopt_after": True},
        )
        assert v_res.status_code == 201, v_res.text
        v_data = v_res.json()
        variant1 = v_data["variant"]
        assert variant1["source_take_id"] == take1["id"]
        assert variant1["post_speed"] == 1.25
        assert variant1["duration_ms"] < take1["duration_ms"]
        assert v_data["adopted"] is True

        # Original Take WAV must be completely untouched!
        assert orig_take_path.read_bytes() == orig_take_bytes
        assert Path(variant1["file_path"]).is_file()
        assert Path(variant1["file_path"]) != orig_take_path

        # Stream variant WAV via REST endpoint
        stream_res = client.get(f"/api/v1/variants/{variant1['id']}/audio")
        assert stream_res.status_code == 200
        assert stream_res.headers["content-type"].startswith("audio/wav")

        # Verify list_project_dialogues resolves adopted variant as playable audio
        dlgs = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        a1 = dlgs[0]["assignments"][0]
        assert a1["selected_audio_type"] == "variant"
        assert a1["selected_audio_id"] == variant1["id"]
        assert a1["playable_audio_type"] == "variant"
        assert a1["playable_audio_id"] == variant1["id"]
        assert a1["playable_duration_ms"] == variant1["duration_ms"]
        assert a1["playable_file_path"] == variant1["file_path"]
        assert a1["selected_variant_post_speed"] == 1.25
        assert a1["variant_count"] == 1

        # Batch speed variant on both assignments (dc1 adopts variant, so batch MUST still source take1!)
        batch_res = client.post(
            f"/api/v1/projects/{proj['id']}/variants/speed-batch",
            json={
                "dialogue_character_ids": [dc1_id, dc2_id],
                "post_speed": 1.15,
                "source_mode": "adopted_or_latest",
                "adopt_after": True,
            },
        )
        assert batch_res.status_code == 201, batch_res.text
        batch_data = batch_res.json()
        assert batch_data["created_count"] == 2
        assert batch_data["failed_count"] == 0
        # Confirm dc1's new variant was derived from original take1 (not chained from variant1!)
        variants1 = client.get(f"/api/v1/dialogue-characters/{dc1_id}/variants").json()
        assert len(variants1) == 2
        assert all(v["source_take_id"] == take1["id"] for v in variants1)

        # Export adopted audio with {variant} placeholder and check manifest.json & manifest.csv
        export_dir = tmp_path / "exported-phase3a"
        exp_res = client.post(
            f"/api/v1/projects/{proj['id']}/export-audio",
            json={
                "selection_mode": "adopted_only",
                "filename_template": "{order}_{character}{variant}.wav",
                "output_dir": str(export_dir),
                "include_json_manifest": True,
                "include_csv_manifest": True,
            },
        )
        assert exp_res.status_code == 200, exp_res.text
        exp = exp_res.json()
        assert exp["exported_count"] == 2
        assert exp["verified"] is True
        assert (export_dir / "0001_speaker_a_speed115.wav").is_file()

        mj = json.loads((export_dir / "manifest.json").read_text(encoding="utf-8"))
        assert mj["items"][0]["selected_audio_type"] == "variant"
        assert mj["items"][0]["audio_variant_id"] != ""
        assert mj["items"][0]["post_speed"] == 1.15
        assert mj["items"][0]["duration_mode"] == "seconds"
        assert mj["items"][0]["target_seconds"] == 2.4

        with (export_dir / "manifest.csv").open("r", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        assert len(rows) == 2
        assert rows[0]["selected_audio_type"] == "variant"
        assert rows[0]["post_speed"] == "1.15"

        # Delete currently adopted variant -> must safely revert adoption to original Take (never delete Take!)
        adopted_vid = variants1[0]["id"]
        del_res = client.delete(f"/api/v1/variants/{adopted_vid}?delete_file=true")
        assert del_res.status_code == 200
        assert del_res.json()["reverted_to_take_id"] == take1["id"]
        assert del_res.json()["file_deleted"] is True
        assert orig_take_path.is_file()

        dlgs_after = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        a1_after = dlgs_after[0]["assignments"][0]
        assert a1_after["selected_audio_type"] == "take"
        assert a1_after["selected_audio_id"] == take1["id"]
