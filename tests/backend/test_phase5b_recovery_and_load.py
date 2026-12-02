"""Phase 5B tests: integrity check, incomplete WAV detection, cache cleanup, disk-space guard, and 1,000-line scale load test."""
from __future__ import annotations

import shutil
import time
from collections import namedtuple
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import AppPaths
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app


def _make_client(tmp_path: Path, *, start_worker: bool = True) -> TestClient:
    paths = AppPaths(repo_root=Path(__file__).resolve().parents[2], user_data_dir=tmp_path / "ud")
    paths.ensure_directories()
    app = create_app(paths=paths, engine_override=MockTTSEngineAdapter(), start_worker=start_worker)
    return TestClient(app)


def _wait_idle(client: TestClient, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        s = client.get("/api/v1/jobs").json()["summary"]
        if s["queued"] == 0 and s["running"] == 0:
            return
        time.sleep(0.05)


def test_integrity_detects_corrupt_wav_and_cache_cleanup_protects_takes(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        st = client.app.state.studio
        ch = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        proj = client.post("/api/v1/projects", json={"name": "整合性検証"}).json()
        dlg = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0001", "text": "整合性の検証。", "character_ids": [ch["id"]]},
        ).json()
        dc_id = dlg["assignments"][0]["id"]
        client.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc_id]})
        _wait_idle(client)

        takes = client.get(f"/api/v1/dialogue-characters/{dc_id}/takes").json()
        good_wav = Path(takes[0]["file_path"])
        assert good_wav.is_file()

        # Seed disposable preview/waveform caches + orphan .tmp file
        prev_file = st.paths.previews_dir / "preview_old.wav"
        prev_file.write_bytes(b"preview-cache")
        st.paths.waveforms_dir.mkdir(parents=True, exist_ok=True)
        wf_file = st.paths.waveforms_dir / "wf_old.json"
        wf_file.write_text("{}", encoding="utf-8")
        orphan_tmp = st.paths.takes_dir / ".leftover.wav.tmp"
        orphan_tmp.write_bytes(b"partial")

        # Initial integrity is clean
        ic1 = client.get("/api/v1/system/integrity").json()
        assert ic1["db_ok"] is True
        assert ic1["foreign_key_ok"] is True
        assert ic1["audio_check"]["incomplete_takes"] == 0
        assert ic1["orphan_tmp_files"]["count"] == 1

        # Cleanup cache removes only disposable caches & orphan .tmp, NEVER real takes
        clean_res = client.post(
            "/api/v1/system/cleanup-cache",
            json={"previews": True, "waveforms": True, "orphan_tmp": True},
        ).json()
        assert clean_res["deleted_files"] == 3
        assert not prev_file.exists()
        assert not wf_file.exists()
        assert not orphan_tmp.exists()
        assert good_wav.is_file()

        # Simulate a truncated/corrupted WAV from sudden power loss
        good_wav.write_bytes(b"CORRUPT")
        ic2 = client.get("/api/v1/system/integrity?sync_incomplete=true").json()
        assert ic2["audio_check"]["incomplete_takes"] == 1
        assert len(ic2["audio_check"]["issues"]) == 1
        # File itself is preserved (non-destructive), but flagged incomplete in DB
        assert good_wav.is_file()
        takes_after = client.get(f"/api/v1/dialogue-characters/{dc_id}/takes").json()
        assert takes_after[0]["is_incomplete"] is True


def test_disk_space_guard_blocks_generation_and_backup_cleanly(tmp_path: Path, monkeypatch) -> None:
    FakeUsage = namedtuple("usage", ["total", "used", "free"])
    with _make_client(tmp_path) as client:
        ch = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        proj = client.post("/api/v1/projects", json={"name": "容量不足テスト"}).json()
        dlg = client.post(
            f"/api/v1/projects/{proj['id']}/dialogues",
            json={"external_id": "0001", "text": "ディスク容量チェック。", "character_ids": [ch["id"]]},
        ).json()
        dc_id = dlg["assignments"][0]["id"]

        # Simulate only 10 MB free (below default 500 MB threshold)
        monkeypatch.setattr(
            shutil,
            "disk_usage",
            lambda _path: FakeUsage(total=100 * 1024**3, used=99 * 1024**3, free=10 * 1024**2),
        )

        # Backup returns 507 Insufficient Storage
        bak = client.post("/api/v1/backups/full", json={"include_audio": False})
        assert bak.status_code == 507

        # Queued generation job fails cleanly with error_code=DISK_FULL
        client.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc_id]})
        _wait_idle(client)
        jobs = client.get("/api/v1/jobs").json()["jobs"]
        assert jobs[0]["status"] == "failed"
        assert jobs[0]["error_code"] == "DISK_FULL"


def test_1000_dialogues_3000_assignments_scale_and_online_backup(tmp_path: Path) -> None:
    """Stress test: 1,000 dialogues x 3 characters = 3,000 assignments + staleness + CSV export + online backup."""
    with _make_client(tmp_path, start_worker=False) as client:
        c1 = client.post("/api/v1/characters", json={"slug": "speaker_a", "name": "キャラクターA"}).json()
        c2 = client.post("/api/v1/characters", json={"slug": "speaker_b", "name": "キャラクターB"}).json()
        c3 = client.post("/api/v1/characters", json={"slug": "speaker_c", "name": "キャラクターC"}).json()
        char_ids = [c1["id"], c2["id"], c3["id"]]

        proj = client.post("/api/v1/projects", json={"name": "1000行3キャラ負荷検証"}).json()

        # Insert 1,000 dialogues in two 500-row batches (3,000 M:N assignments total)
        for batch in range(2):
            start = batch * 500 + 1
            items = [
                {
                    "external_id": f"{i:04d}",
                    "category": f"章{(i % 5) + 1}",
                    "text": f"負荷検証用の台本セリフ第{i}番です。",
                    "character_ids": char_ids,
                }
                for i in range(start, start + 500)
            ]
            res = client.post(
                f"/api/v1/projects/{proj['id']}/dialogues/bulk",
                json={"items": items},
            )
            assert res.status_code == 201
            assert res.json()["count"] == 500

        # 1) List 1,000 dialogues (3,000 assignments)
        t0 = time.perf_counter()
        dlgs = client.get(f"/api/v1/projects/{proj['id']}/dialogues").json()
        list_sec = time.perf_counter() - t0
        assert len(dlgs) == 1000
        assert sum(len(d["assignments"]) for d in dlgs) == 3000
        assert list_sec < 8.0

        # 2) Staleness scan across 3,000 assignments
        t1 = time.perf_counter()
        scan = client.post(
            f"/api/v1/projects/{proj['id']}/staleness/scan",
            json={"sync_flags": True},
        )
        scan_sec = time.perf_counter() - t1
        assert scan.status_code == 200
        assert scan_sec < 8.0

        # 3) Wide CSV export of 1,000 rows
        t2 = time.perf_counter()
        csv_res = client.post(
            f"/api/v1/projects/{proj['id']}/export-csv",
            json={"format_type": "wide"},
        )
        csv_sec = time.perf_counter() - t2
        assert csv_res.status_code == 200
        assert csv_res.json()["row_count"] == 1000
        assert csv_sec < 8.0

        # 4) SQLite online backup + dry-run inspect on 3,000-assignment DB
        t3 = time.perf_counter()
        bak = client.post("/api/v1/backups/full", json={"include_audio": False})
        bak_sec = time.perf_counter() - t3
        assert bak.status_code == 201
        assert bak.json()["counts"]["dialogues"] == 1000
        assert bak.json()["counts"]["dialogue_characters"] == 3000
        assert bak_sec < 8.0

        insp = client.post("/api/v1/backups/inspect", json={"zip_path": bak.json()["path"]}).json()
        assert insp["valid"] is True
        assert insp["counts"]["dialogue_characters"] == 3000
