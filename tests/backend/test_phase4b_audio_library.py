"""Phase 4B tests: migration 004->005 compatibility, cross-project library, confirmed reuse, asset ledger & reference promotion."""
from __future__ import annotations

import json
import wave
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import AppPaths
from app.db.database import Database, utc_now_iso
from app.db.migrations import MIGRATIONS, run_migrations
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    paths = AppPaths(repo_root=Path(__file__).resolve().parents[2], user_data_dir=tmp_path / "ud")
    app = create_app(paths=paths, engine_override=MockTTSEngineAdapter(), start_worker=True)
    return TestClient(app)


def _write_wav(path: Path, *, frames: int = 2400, sample: bytes = b"\x05\x00") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(sample * frames)


def test_migration_004_to_005_forward_compatible(tmp_path: Path) -> None:
    """Simulate an existing Phase 3 DB (schema version 004) and migrate safely to 005."""
    db_path = tmp_path / "legacy_004.db"
    db = Database(db_path)

    # Manually apply ONLY migrations 1..4
    with db.transaction() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
            """
        )
        for ver, name, fn in MIGRATIONS:
            if ver > 4:
                continue
            fn(conn)
            conn.execute(
                "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                (ver, name, utc_now_iso()),
            )
        # Seed legacy data in projects, characters, audio_assets
        now = utc_now_iso()
        conn.execute(
            "INSERT INTO projects (id, name, created_at, updated_at) VALUES ('p1', '既存作品', ?, ?)",
            (now, now),
        )
        conn.execute(
            "INSERT INTO characters (id, slug, name, created_at, updated_at) VALUES ('c1', 'speaker_a', 'キャラクターA', ?, ?)",
            (now, now),
        )
        conn.execute(
            """
            INSERT INTO audio_assets (id, character_id, asset_type, storage_mode, filename, file_path, created_at)
            VALUES ('a1', 'c1', 'reference', 'reference', 'old.wav', 'C:/old.wav', ?)
            """,
            (now,),
        )

    # Now run full migrations -> should apply versions 5..6 cleanly without data loss
    newly_applied = run_migrations(db)
    assert newly_applied == [5, 6]
    # Re-running is idempotent
    assert run_migrations(db) == []

    with db.readonly() as conn:
        asset = conn.execute("SELECT * FROM audio_assets WHERE id = 'a1'").fetchone()
        assert asset is not None
        assert asset["filename"] == "old.wav"
        assert asset["category"] == ""
        assert asset["updated_at"] == asset["created_at"]
        # New table exists
        cnt = conn.execute("SELECT COUNT(*) AS c FROM audio_reuse_links").fetchone()["c"]
        assert cnt == 0


def test_cross_project_library_reuse_and_export(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        c1 = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        p_lib = client.post(
            "/api/v1/projects", json={"name": "挨拶素材集", "project_type": "voice_library"}
        ).json()
        p_vid = client.post(
            "/api/v1/projects", json={"name": "能舞台解説 #01", "project_type": "video_script"}
        ).json()

        d_lib = client.post(
            f"/api/v1/projects/{p_lib['id']}/dialogues",
            json={
                "external_id": "0001",
                "category": "相づち",
                "text": "なるほどね！",
                "character_ids": [c1["id"]],
            },
        ).json()
        dc_lib = d_lib["assignments"][0]["id"]

        client.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc_lib]})
        assert client.app.state.studio.queue.wait_until_idle(timeout_sec=10.0)
        takes = client.get(f"/api/v1/dialogue-characters/{dc_lib}/takes").json()
        assert len(takes) == 1
        take_id = takes[0]["id"]

        # Not adopted yet -> adopted_only=True returns 0, adopted_only=False returns 1
        lib0 = client.get("/api/v1/library/audio?adopted_only=true").json()
        assert lib0["total"] == 0
        lib_all = client.get("/api/v1/library/audio?adopted_only=false").json()
        assert lib_all["total"] == 1

        # Adopt the library take
        client.post(f"/api/v1/dialogue-characters/{dc_lib}/adopt/{take_id}")
        lib1 = client.get("/api/v1/library/audio?adopted_only=true&q=なるほど").json()
        assert lib1["total"] == 1
        assert lib1["items"][0]["project_name"] == "挨拶素材集"
        assert lib1["items"][0]["category"] == "相づち"

        # Create dialogue in video project with same text -> MUST NOT auto-adopt
        d_vid = client.post(
            f"/api/v1/projects/{p_vid['id']}/dialogues",
            json={"external_id": "0015", "text": "なるほどね！", "character_ids": [c1["id"]]},
        ).json()
        dc_vid = d_vid["assignments"][0]["id"]
        assert d_vid["assignments"][0]["selected_audio_id"] is None

        # Candidate search suggests the library take with exact-text match reason
        cands = client.get(
            f"/api/v1/library/audio/candidates?dialogue_character_id={dc_vid}"
        ).json()
        assert len(cands["candidates"]) == 1
        assert cands["candidates"][0]["audio_id"] == take_id
        assert "完全一致" in cands["candidates"][0]["match_reason"]

        # User explicitly confirms reuse
        reuse_res = client.post(
            f"/api/v1/dialogue-characters/{dc_vid}/reuse-audio",
            json={"source_type": "take", "source_id": take_id, "notes": "挨拶素材集から流用"},
        )
        assert reuse_res.status_code == 201
        link_id = reuse_res.json()["reuse_link"]["id"]

        # Stream reused audio works
        audio_resp = client.get(f"/api/v1/reused-audio/{link_id}/audio")
        assert audio_resp.status_code == 200
        assert len(audio_resp.content) > 44

        # Dialogue list exposes playable_audio_type == 'reuse'
        vid_dlgs = client.get(f"/api/v1/projects/{p_vid['id']}/dialogues").json()
        a_vid = vid_dlgs[0]["assignments"][0]
        assert a_vid["selected_audio_type"] == "reuse"
        assert a_vid["playable_audio_type"] == "reuse"
        assert a_vid["playable_audio_id"] == link_id
        assert a_vid["reused_source_project_name"] == "挨拶素材集"

        # Library reuse_count reflects usage
        lib2 = client.get("/api/v1/library/audio?adopted_only=true").json()
        assert lib2["items"][0]["reuse_count"] == 1

        # Batch audio export includes reused adopted audio + manifest fields
        export_dir = tmp_path / "export_out"
        exp = client.post(
            f"/api/v1/projects/{p_vid['id']}/export-audio",
            json={
                "selection_mode": "adopted_only",
                "output_dir": str(export_dir),
                "include_json_manifest": True,
                "include_csv_manifest": True,
            },
        )
        assert exp.status_code == 200
        exp_data = exp.json()
        assert exp_data["exported_count"] == 1
        assert exp_data["verified"] is True
        mj = json.loads(Path(exp_data["manifest_json_path"]).read_text(encoding="utf-8"))
        assert mj["items"][0]["selected_audio_type"] == "reuse"
        assert mj["items"][0]["reuse_link_id"] == link_id
        assert mj["items"][0]["reused_source_project"] == "挨拶素材集"

        # Promote generated take to reference audio asset & apply to character preset
        preset_id = c1["presets"][0]["id"]
        promo = client.post(
            "/api/v1/audio-assets/promote",
            json={
                "source_type": "take",
                "source_id": take_id,
                "storage_mode": "managed",
                "apply_to_preset_id": preset_id,
            },
        )
        assert promo.status_code == 201
        promo_data = promo.json()
        assert promo_data["asset"]["asset_type"] == "reference"
        assert promo_data["asset"]["storage_mode"] == "managed"
        assert promo_data["updated_preset"]["speaker_mode"] == "ref_wav"
        assert promo_data["asset"]["file_path"] in promo_data["updated_preset"]["ref_audio_paths"]


def test_external_audio_assets_folder_scan_duplicates_and_relink(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        c1 = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        src_dir = tmp_path / "ext_refs"
        f1 = src_dir / "ref_01.wav"
        f2 = src_dir / "ref_02_dup.wav"
        f3 = src_dir / "ref_03.wav"
        _write_wav(f1, frames=2400, sample=b"\x10\x00")
        _write_wav(f2, frames=2400, sample=b"\x10\x00")  # exact duplicate of f1
        _write_wav(f3, frames=3600, sample=b"\x20\x00")

        # Folder scan with skip_duplicates=True registers 2 and skips 1 duplicate
        scan = client.post(
            "/api/v1/audio-assets/scan-folder",
            json={
                "folder_path": str(src_dir),
                "character_id": c1["id"],
                "asset_type": "reference",
                "storage_mode": "reference",
                "category": "参照音声",
                "skip_duplicates": True,
            },
        )
        assert scan.status_code == 201
        assert scan.json()["registered_count"] == 2
        assert scan.json()["skipped_count"] == 1

        # Explicitly register f2 -> succeeds and reports duplicate_existing
        reg_dup = client.post(
            "/api/v1/audio-assets",
            json={"file_path": str(f2), "character_id": c1["id"], "storage_mode": "reference"},
        )
        assert reg_dup.status_code == 201
        assert len(reg_dup.json()["duplicate_existing"]) == 1

        # Move f3 away -> verify detects 1 missing asset and 1 duplicate group
        moved_f3 = tmp_path / "moved_ref_03.wav"
        f3.rename(moved_f3)
        ver = client.post("/api/v1/audio-assets/verify").json()
        assert ver["missing_count"] == 1
        assert ver["duplicate_group_count"] == 1

        # Relink missing asset to new path -> missing resolved
        missing_id = ver["missing_asset_ids"][0]
        upd = client.patch(
            f"/api/v1/audio-assets/{missing_id}",
            json={"file_path": str(moved_f3), "notes": "再設定済み"},
        )
        assert upd.status_code == 200
        assert upd.json()["is_missing"] is False
        assert upd.json()["file_exists"] is True

        # Deleting ledger record NEVER deletes the user's file on disk
        del_res = client.delete(f"/api/v1/audio-assets/{missing_id}")
        assert del_res.status_code == 200
        assert moved_f3.is_file()
