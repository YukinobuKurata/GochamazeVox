"""Phase 5A tests: SQLite online backup & restore, project ZIP backup, OAuth exclusion, Zip Slip/bomb guards, auto backup rotation."""
from __future__ import annotations

import json
import os
import sqlite3
import time
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import AppPaths
from app.core.security import ZipSecurityError, validate_zip_archive
from app.db.database import Database
from app.db.migrations import MIGRATIONS, run_migrations
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app
from app.services.backup_service import prune_auto_backups, run_daily_auto_backup_if_needed


def _make_client(tmp_path: Path, *, start_worker: bool = True) -> TestClient:
    paths = AppPaths(repo_root=Path(__file__).resolve().parents[2], user_data_dir=tmp_path / "ud")
    paths.ensure_directories()
    app = create_app(paths=paths, engine_override=MockTTSEngineAdapter(), start_worker=start_worker)
    return TestClient(app)


def _wait_idle(client: TestClient, timeout: float = 10.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        s = client.get("/api/v1/jobs").json()["summary"]
        if s["queued"] == 0 and s["running"] == 0:
            return
        time.sleep(0.05)


def test_full_backup_and_restore_with_audio_and_oauth_exclusion(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        st = client.app.state.studio
        # Plant fake Google OAuth secrets and logs that MUST NEVER appear in any backup ZIP
        oauth_dir = st.paths.config_dir / "google_oauth"
        oauth_dir.mkdir(parents=True, exist_ok=True)
        (oauth_dir / "client_secret.json").write_text(
            json.dumps({"installed": {"client_id": "cid", "client_secret": "SUPER_SECRET_XYZ"}}),
            encoding="utf-8",
        )
        (oauth_dir / "token.json").write_text(
            json.dumps({"refresh_token": "SECRET_REFRESH_TOKEN_999"}),
            encoding="utf-8",
        )

        # Create character, project, dialogue, generate real mock WAV
        ch = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        proj = client.post("/api/v1/projects", json={"name": "バックアップ対象"}).json()
        dlg = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0001", "text": "バックアップの検証セリフです。", "character_ids": [ch["id"]]},
        ).json()
        dc_id = dlg["assignments"][0]["id"]
        client.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc_id]})
        _wait_idle(client)

        takes_before = client.get(f"/api/v1/dialogue-characters/{dc_id}/takes").json()
        assert len(takes_before) == 1
        take_file = Path(takes_before[0]["file_path"])
        assert take_file.is_file()
        original_wav_bytes = take_file.read_bytes()

        # 1) Create full backup WITH audio
        bak_res = client.post(
            "/api/v1/backups/full",
            json={"include_audio": True, "note": "テスト用フルバックアップ"},
        )
        assert bak_res.status_code == 201
        bak_info = bak_res.json()
        bak_path = Path(bak_info["path"])
        assert bak_path.is_file()
        assert bak_info["audio_file_count"] >= 1

        # Verify zero OAuth/secret entries in ZIP
        with zipfile.ZipFile(bak_path, "r") as zf:
            names = zf.namelist()
            assert "database/irodori_studio.db" in names
            assert "backup_manifest.json" in names
            for name in names:
                assert "google_oauth" not in name.lower()
                assert "client_secret" not in name.lower()
                assert "token.json" not in name.lower()
            raw_manifest = zf.read("backup_manifest.json").decode("utf-8")
            assert "SUPER_SECRET_XYZ" not in raw_manifest
            assert "SECRET_REFRESH_TOKEN_999" not in raw_manifest

        # 2) Dry-run inspect succeeds
        insp = client.post("/api/v1/backups/inspect", json={"zip_path": str(bak_path)})
        assert insp.status_code == 200
        insp_data = insp.json()
        assert insp_data["valid"] is True
        assert insp_data["backup_type"] == "full"
        assert insp_data["counts"]["projects"] == 1
        assert insp_data["counts"]["audio_takes"] == 1

        # 3) Mutate DB (delete project) AND remove WAV file to simulate data loss
        del_res = client.delete(f"/api/v1/projects/{proj['id']}")
        assert del_res.status_code == 200
        assert client.get("/api/v1/projects").json() == []
        take_file.unlink()
        assert not take_file.exists()

        # Confirm=false MUST be rejected
        r_no_confirm = client.post(
            "/api/v1/backups/restore/full",
            json={"zip_path": str(bak_path), "confirm": False},
        )
        assert r_no_confirm.status_code == 400

        # 4) Execute full restore
        rest_res = client.post(
            "/api/v1/backups/restore/full",
            json={"zip_path": str(bak_path), "confirm": True},
        )
        assert rest_res.status_code == 200
        rest_data = rest_res.json()
        assert rest_data["restored"] is True
        assert Path(rest_data["pre_restore_db_path"]).is_file()

        # Verify project, dialogue, take AND WAV file are fully restored
        projects_after = client.get("/api/v1/projects").json()
        assert len(projects_after) == 1
        assert projects_after[0]["name"] == "バックアップ対象"
        assert take_file.is_file()
        assert take_file.read_bytes() == original_wav_bytes
        # Verify existing Google OAuth credentials were NOT touched or deleted
        assert (oauth_dir / "client_secret.json").is_file()
        assert (oauth_dir / "token.json").is_file()


def test_project_zip_backup_and_nondestructive_restore(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        ch = client.post("/api/v1/characters", json={"slug": "speaker_b", "name": "キャラクターB"}).json()
        proj = client.post("/api/v1/projects", json={"name": "第1話台本"}).json()
        dlg = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0001", "text": "プロジェクト単位バックアップ。", "character_ids": [ch["id"]]},
        ).json()
        dc_id = dlg["assignments"][0]["id"]
        client.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc_id]})
        _wait_idle(client)
        takes = client.get(f"/api/v1/dialogue-characters/{dc_id}/takes").json()
        t_id = takes[0]["id"]
        client.post(f"/api/v1/dialogue-characters/{dc_id}/adopt/{t_id}")

        pbak = client.post(
            f"/api/v1/backups/projects/{proj['id']}",
            json={"include_audio": True, "note": "第1話完成"},
        )
        assert pbak.status_code == 201
        pbak_path = pbak.json()["path"]
        assert pbak.json()["audio_file_count"] == 1

        # Restore non-destructively as a new project
        prest = client.post(
            "/api/v1/backups/restore/project",
            json={"zip_path": pbak_path, "name_override": "第1話台本 (復元テスト)"},
        )
        assert prest.status_code == 201
        pdata = prest.json()
        assert pdata["project"]["id"] != proj["id"]
        assert pdata["project"]["name"] == "第1話台本 (復元テスト)"
        assert pdata["imported_dialogues"] == 1
        assert pdata["restored_takes"] == 1

        # Original project remains intact
        all_projs = client.get("/api/v1/projects").json()
        assert len(all_projs) == 2

        # Restored project has its own adopted Take WAV file
        restored_dlgs = client.get(f"/api/v1/projects/{pdata['project']['id']}/dialogues").json()
        restored_a = restored_dlgs[0]["assignments"][0]
        assert restored_a["selected_audio_type"] == "take"
        assert restored_a["selected_audio_id"] is not None
        restored_takes = client.get(f"/api/v1/dialogue-characters/{restored_a['id']}/takes").json()
        assert len(restored_takes) == 1
        assert restored_takes[0]["file_exists"] is True
        assert restored_takes[0]["file_path"] != takes[0]["file_path"]


def test_zip_slip_and_tampered_checksum_and_future_schema_rejected(tmp_path: Path) -> None:
    with _make_client(tmp_path, start_worker=False) as client:
        bdir = client.app.state.studio.paths.backups_dir

        # 1) Zip Slip traversal attack
        slip_zip = bdir / "evil_slip.zip"
        with zipfile.ZipFile(slip_zip, "w") as zf:
            zf.writestr("../../outside_evil.txt", b"pwned")
        try:
            validate_zip_archive(slip_zip)
            raise AssertionError("Expected ZipSecurityError for Zip Slip")
        except ZipSecurityError:
            pass
        r_slip = client.post("/api/v1/backups/inspect", json={"zip_path": str(slip_zip)})
        assert r_slip.status_code == 400

        # 2) Drive letter attack
        drive_zip = bdir / "evil_drive.zip"
        with zipfile.ZipFile(drive_zip, "w") as zf:
            zf.writestr("C:/Windows/evil.txt", b"pwned")
        r_drive = client.post("/api/v1/backups/inspect", json={"zip_path": str(drive_zip)})
        assert r_drive.status_code == 400

        # 3) Tampered checksum & future schema version rejected
        valid_bak = client.post("/api/v1/backups/full", json={"include_audio": False}).json()
        tampered_zip = bdir / "tampered.zip"
        with zipfile.ZipFile(valid_bak["path"], "r") as src_zf, zipfile.ZipFile(tampered_zip, "w") as dst_zf:
            for item in src_zf.infolist():
                raw = src_zf.read(item.filename)
                if item.filename == "backup_manifest.json":
                    m = json.loads(raw.decode("utf-8"))
                    m["db_schema_version"] = MIGRATIONS[-1][0] + 99
                    m["files"][0]["sha256"] = "0" * 64
                    raw = json.dumps(m).encode("utf-8")
                dst_zf.writestr(item, raw)

        insp = client.post("/api/v1/backups/inspect", json={"zip_path": str(tampered_zip)}).json()
        assert insp["valid"] is False
        assert len(insp["errors"]) >= 2

        r_rest = client.post(
            "/api/v1/backups/restore/full",
            json={"zip_path": str(tampered_zip), "confirm": True},
        )
        assert r_rest.status_code == 400


def test_auto_daily_backup_once_per_day_and_retention_pruning(tmp_path: Path) -> None:
    with _make_client(tmp_path, start_worker=False) as client:
        st = client.app.state.studio
        # First auto-run creates today's backup
        r1 = run_daily_auto_backup_if_needed(db=st.db, paths=st.paths, repo=st.repo)
        assert r1["ran"] is True
        # Second run same day is skipped
        r2 = run_daily_auto_backup_if_needed(db=st.db, paths=st.paths, repo=st.repo)
        assert r2["ran"] is False
        assert r2["reason"] == "already_exists_today"

        # Seed older synthetic auto backups + a manual backup; prune to retention=3
        bdir = st.paths.backups_dir
        manual = bdir / "irodori_backup_db_only_261101_000000.zip"
        manual.write_bytes(b"manual-keep")
        base_t = time.time() - 10000
        for idx in range(5):
            p = bdir / f"auto_2026110{idx + 1}_090000.zip"
            p.write_bytes(b"auto")
            os.utime(p, (base_t + idx * 10, base_t + idx * 10))

        removed = prune_auto_backups(st.paths, retention=3)
        assert len(removed) == 3  # 1 today + 5 older = 6 -> 3 removed, 3 kept
        assert manual.is_file()  # manual backups MUST NEVER be pruned

        # Path traversal on delete endpoint rejected
        r_bad_del = client.delete("/api/v1/backups/..%5Cdatabase%5Cirodori_studio.db")
        assert r_bad_del.status_code in (400, 404)


def test_pre_migration_auto_backup_created_when_upgrading_older_db(tmp_path: Path) -> None:
    db_path = tmp_path / "ud" / "database" / "irodori_studio.db"
    backups_dir = tmp_path / "ud" / "backups"
    backups_dir.mkdir(parents=True, exist_ok=True)
    db = Database(db_path)

    # Apply only migration 001 manually to simulate an older DB
    with db.transaction() as conn:
        conn.execute(
            "CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"
        )
        MIGRATIONS[0][2](conn)
        conn.execute(
            "INSERT INTO schema_migrations (version, name, applied_at) VALUES (1, '001_initial_schema', '2026-01-01T00:00:00Z')"
        )

    applied = run_migrations(db, backups_dir=backups_dir)
    assert applied == [2, 3, 4, 5, 6]
    pre_migs = list(backups_dir.glob("pre-migrate_v1_to_v6_*.db"))
    assert len(pre_migs) == 1
    # Verify the pre-migration backup itself is a valid SQLite DB at version 1
    conn = sqlite3.connect(str(pre_migs[0]))
    try:
        max_v = conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0]
        assert max_v == 1
    finally:
        conn.close()
