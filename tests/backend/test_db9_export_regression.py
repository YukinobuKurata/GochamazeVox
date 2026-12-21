"""Dedicated regression tests for DB 9 compatibility, adoption protection, and export integrity."""
from __future__ import annotations

import csv
import hashlib
import json
import runpy
import shutil
import sqlite3
import struct
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.errors import AppError
from app.db.database import Database, dumps_json, utc_now_iso
from app.db.migrations import MIGRATIONS, migrate
from app.main import create_app
from app.services import repo
from app.services.script_export import _result_values
from app.services.take_files import insert_take

BASE_URL = "http://127.0.0.1:18766"


def _write_wav(path: Path, sample_value: int, *, channels: int = 1, rate: int = 48000, frames: int = 4800) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as output:
        output.setparams((channels, 2, rate, 0, "NONE", "not compressed"))
        output.writeframes(struct.pack("<h", sample_value) * channels * frames)
    return path.read_bytes()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _create_take(
    conn: sqlite3.Connection,
    paths,
    project: dict,
    line: dict,
    *,
    take_no: int,
    sample_value: int,
    frames: int = 4800,
    rate: int = 48000,
    rating: int | None = None,
    rejected: bool = False,
    adopt: bool = False,
    conditions: dict | None = None,
    created_at: str = "2026-12-13T04:00:00.000+00:00",
) -> tuple[str, Path, bytes]:
    wav_path = paths.projects_dir / project["folder_name"] / "takes" / f"{line['source_id_text']}_t{take_no:03d}.wav"
    raw = _write_wav(wav_path, sample_value, rate=rate, frames=frames)
    take_id = insert_take(
        conn,
        line_id=line["id"],
        take_no=take_no,
        file_rel_path=wav_path.relative_to(paths.data_dir).as_posix(),
        duration_sec=frames / rate,
        sample_rate=rate,
        seed=100 + take_no,
        base_seed=100,
        candidate_index=take_no - 1,
        fingerprint=f"fp-{line['source_id_text']}-{take_no}",
        fingerprint_parts={"text": line.get("reading") or line.get("text") or ""},
        conditions=conditions or {"model": {"kind": "normal"}, "request": {"text": line.get("reading") or line.get("text") or ""}},
        job_id=None,
        created_at=created_at,
        location="local",
        gpu_name=None,
        task_id=None,
    )
    if rating is not None or rejected:
        conn.execute("UPDATE takes SET rating = ?, rejected = ? WHERE id = ?", (rating, int(rejected), take_id))
    if adopt:
        conn.execute("UPDATE lines SET adopted_take_id = ? WHERE id = ?", (take_id, line["id"]))
    return take_id, wav_path, raw


def _verify_export(receipt: dict, lines: list[dict] | None = None) -> dict:
    verifier = Path(__file__).resolve().parents[2] / "skills/gochamazevox-operation-guide/scripts/verify_export.py"
    if not verifier.is_file():
        pytest.skip("Private-only export verifier")
    verify = runpy.run_path(str(verifier))["verify"]
    return verify(receipt, lines=lines)


def test_db9_reopen_restart_job_handling_and_backup_restore(tmp_path: Path) -> None:
    data_dir = tmp_path / "db9-live"
    backup_dir = tmp_path / "db9-backups"
    backup_dir.mkdir()

    # 1. Populate synthetic DB 9 with adoptions, text!=reading, conditions, requests, and active/terminal jobs.
    with TestClient(create_app(data_dir=data_dir), base_url=BASE_URL) as client:
        c = client.app.state.container
        # Keep the synthetic queued job idle until the next startup examines the saved state.
        c.generation.pause()
        now = utc_now_iso()
        with c.db.transaction() as conn:
            project = repo.create_project(conn, "DB9継続試験")
            repo.create_character(conn, "aki", "アキ", voice_mode="voice_caption", voice_caption="落ち着いた声")
            line_adopted = repo.create_line(
                conn, project["id"], source_id_text="001", order_value=10.0,
                speaker="アキ", text="｜漢字《かんじ》の原文", reading="かんじのよみ",
            )
            line_other = repo.create_line(
                conn, project["id"], source_id_text="002", order_value=20.0,
                speaker="アキ", text="別セリフ", reading="",
            )
            cond = {"model": {"kind": "normal"}, "request": {"text": "かんじのよみ"}, "speed": 1.05}
            t1_id, t1_path, _ = _create_take(
                conn, c.paths, project, line_adopted, take_no=1, sample_value=321,
                rating=5, adopt=True, conditions=cond,
            )
            conn.execute(
                "INSERT INTO generation_jobs (id, project_id, kind, line_id, requested_count, done_count, options_json, "
                "status, queue_order, created_at, finished_at) VALUES "
                "('job-done', ?, 'line', ?, 1, 1, '{\"location\":\"local\",\"request_id\":\"req-keep\"}', 'done', 1.0, ?, ?)",
                (project["id"], line_adopted["id"], now, now),
            )
            conn.execute(
                "INSERT INTO generation_jobs (id, project_id, kind, line_id, requested_count, done_count, options_json, "
                "status, queue_order, created_at, started_at) VALUES "
                "('job-running', ?, 'line', ?, 2, 0, '{\"location\":\"local\",\"request_id\":\"req-run\"}', 'running', 2.0, ?, ?)",
                (project["id"], line_other["id"], now, now),
            )
            conn.execute(
                "INSERT INTO generation_jobs (id, project_id, kind, line_id, requested_count, done_count, options_json, "
                "status, queue_order, created_at) VALUES "
                "('job-queued', ?, 'line', ?, 2, 0, '{\"location\":\"local\",\"request_id\":\"req-run\"}', 'queued', 3.0, ?)",
                (project["id"], line_other["id"], now),
            )
            conn.execute(
                "INSERT INTO generation_requests (id, project_id, signature, result_json, created_at) "
                "VALUES ('req-keep', ?, 'sig-1', ?, ?)",
                (project["id"], dumps_json({"job_ids": ["job-done"]}), now),
            )
        wav_hash = _sha256(t1_path)
        assert client.get("/api/v1/app/info").json()["schema_version"] == 9

    # 2. Restart: running job becomes paused (logged once), queue stays interrupted/paused, data preserved.
    with TestClient(create_app(data_dir=data_dir), base_url=BASE_URL) as client:
        c = client.app.state.container
        assert c.generation._paused is True
        assert c.generation.interrupted is True
        assert list((data_dir / "backups/pre-migrate").glob("*")) == []
        with c.db.readonly() as conn:
            statuses = dict(conn.execute("SELECT id, status FROM generation_jobs").fetchall())
            assert statuses == {"job-done": "done", "job-running": "paused", "job-queued": "queued"}
            paused_events = conn.execute(
                "SELECT action, target_id, request_id, result FROM activity WHERE target_id = 'job-running' AND result = 'paused'"
            ).fetchall()
            assert len(paused_events) == 1
            row = conn.execute("SELECT text, reading, adopted_take_id FROM lines WHERE id = ?", (line_adopted["id"],)).fetchone()
            assert (row["text"], row["reading"], row["adopted_take_id"]) == ("｜漢字《かんじ》の原文", "かんじのよみ", t1_id)
            take_cond = json.loads(conn.execute("SELECT conditions_json FROM takes WHERE id = ?", (t1_id,)).fetchone()[0])
            assert take_cond == cond
            assert conn.execute("SELECT signature FROM generation_requests WHERE id = 'req-keep'").fetchone()[0] == "sig-1"
            assert conn.execute("SELECT COUNT(*) FROM takes").fetchone()[0] == 1
        assert _sha256(t1_path) == wav_hash
        backup_info = client.app.state.backup.create(backup_dir)
        assert backup_info["db_version"] == 9

    # 3. Restore DB 9 full backup into a separate copy and verify exact preservation.
    restored_dir = tmp_path / "db9-restored"
    with TestClient(create_app(data_dir=restored_dir), base_url=BASE_URL) as client:
        client.app.state.backup.reserve(backup_dir, backup_info["name"], backup_info["token"])
    with TestClient(create_app(data_dir=restored_dir), base_url=BASE_URL) as client:
        assert client.app.state.backup.list(backup_dir)["result"] == "restored"
        restored_lines = client.get(f"/api/v1/projects/{project['id']}/lines").json()["lines"]
        restored_first = next(row for row in restored_lines if row["id"] == line_adopted["id"])
        assert restored_first["adopted_take_id"] == t1_id
        assert restored_first["text"] == "｜漢字《かんじ》の原文"
        assert restored_first["reading"] == "かんじのよみ"
        restored_wav = restored_dir / t1_path.relative_to(data_dir)
        assert _sha256(restored_wav) == wav_hash
        with client.app.state.container.db.readonly() as conn:
            assert conn.execute("SELECT signature FROM generation_requests WHERE id = 'req-keep'").fetchone()[0] == "sig-1"


def test_db8_upgrade_pre_migrate_backup_old_version_rejection_and_recovery(tmp_path: Path) -> None:
    db8_migrations = tuple(m for m in MIGRATIONS if m.version <= 8)
    data_dir = tmp_path / "db8-source"
    data_dir.mkdir(parents=True)
    db = Database(data_dir / "gochamazevox.sqlite3")
    migrate(db, data_dir / "backups/pre-migrate", migrations=db8_migrations)
    assert db.user_version() == 8

    with db.transaction() as conn:
        project = repo.create_project(conn, "DB8復旧試験")
        line = repo.create_line(
            conn, project["id"], source_id_text="001", order_value=10.0,
            speaker="うき", text="元の台本", reading="もとのだいほん",
        )
        wav = data_dir / "projects" / project["folder_name"] / "takes" / "001_t001.wav"
        _write_wav(wav, 555)
        t1_id = insert_take(
            conn, line_id=line["id"], take_no=1, file_rel_path=wav.relative_to(data_dir).as_posix(),
            duration_sec=0.1, sample_rate=48000, seed=1, base_seed=1, candidate_index=0,
            fingerprint="fp8", fingerprint_parts={}, conditions={"model": {"kind": "normal"}},
            job_id=None, created_at="2026-12-12T00:00:00.000+00:00", location="local", gpu_name=None, task_id=None,
        )
        conn.execute("UPDATE lines SET adopted_take_id = ? WHERE id = ?", (t1_id, line["id"]))
    wav_hash = _sha256(wav)

    # Upgrade 8 -> 9 creates pre-migrate backup and preserves all data.
    with TestClient(create_app(data_dir=data_dir), base_url=BASE_URL) as client:
        assert client.get("/api/v1/app/info").json()["schema_version"] == 9
        listed = client.get(f"/api/v1/projects/{project['id']}/lines").json()["lines"]
        assert listed[0]["adopted_take_id"] == t1_id
        assert _sha256(wav) == wav_hash

    pre_backups = list((data_dir / "backups/pre-migrate").glob("*_v8_to_v9_*.sqlite3"))
    assert len(pre_backups) == 1
    assert Database(pre_backups[0]).user_version() == 8

    # Old build (max schema 8) refuses DB 9 without altering it.
    db9_hash_before = _sha256(data_dir / "gochamazevox.sqlite3")
    with pytest.raises(AppError) as err:
        migrate(Database(data_dir / "gochamazevox.sqlite3"), tmp_path / "unused-pre", migrations=db8_migrations)
    assert err.value.code == "db_too_new"
    assert err.value.params == {"found": 9, "supported": 8}
    assert _sha256(data_dir / "gochamazevox.sqlite3") == db9_hash_before

    # Recovery copy from pre-migrate DB 8 + assets opens cleanly under max schema 8.
    recovered = tmp_path / "db8-recovered"
    recovered.mkdir()
    shutil.copy2(pre_backups[0], recovered / "gochamazevox.sqlite3")
    shutil.copytree(data_dir / "projects", recovered / "projects")
    rec_db = Database(recovered / "gochamazevox.sqlite3")
    assert migrate(rec_db, recovered / "backups/pre-migrate", migrations=db8_migrations) == []
    assert rec_db.user_version() == 8
    with rec_db.readonly() as conn:
        row = conn.execute("SELECT text, reading, adopted_take_id FROM lines WHERE id = ?", (line["id"],)).fetchone()
        assert (row["text"], row["reading"], row["adopted_take_id"]) == ("元の台本", "もとのだいほん", t1_id)
    assert _sha256(recovered / wav.relative_to(data_dir)) == wav_hash


def test_playback_preview_bulk_adopt_clear_undo_and_export_adoption_protection(client: TestClient) -> None:
    c = client.app.state.container
    same_ts = "2026-12-13T04:10:00.000+00:00"
    with c.db.transaction() as conn:
        project = repo.create_project(conn, "採用保護試験")
        l_adopted = repo.create_line(
            conn, project["id"], id="eeeeeeee-0000-4000-8000-000000000001", source_id_text="001",
            order_value=10.0, speaker="あかり", text="採用済みセリフ", created_at=same_ts, updated_at=same_ts,
        )
        l_unadopted = repo.create_line(
            conn, project["id"], id="11111111-0000-4000-8000-000000000002", source_id_text="002",
            order_value=10.0, speaker="あかり", text="同順の未採用セリフ", created_at=same_ts, updated_at=same_ts,
        )
        l_rejected = repo.create_line(
            conn, project["id"], source_id_text="003", order_value=20.0, speaker="あかり", text="ボツのみのセリフ",
        )
        l_ungenerated = repo.create_line(
            conn, project["id"], source_id_text="004", order_value=30.0, speaker="あかり", text="未生成セリフ",
        )
        l_disabled = repo.create_line(
            conn, project["id"], source_id_text="005", order_value=40.0, speaker="SE", text="生成対象外", generate=0,
        )
        t_adopted, _, raw_adopted = _create_take(
            conn, c.paths, project, l_adopted, take_no=1, sample_value=111, rating=4, adopt=True,
        )
        t_alt, _, _ = _create_take(
            conn, c.paths, project, l_adopted, take_no=2, sample_value=112, rating=5, adopt=False,
        )
        t_best, _, raw_best = _create_take(
            conn, c.paths, project, l_unadopted, take_no=1, sample_value=221, rating=4, adopt=False,
        )
        _create_take(conn, c.paths, project, l_unadopted, take_no=2, sample_value=222, rating=None, adopt=False)
        t_rej, _, _ = _create_take(
            conn, c.paths, project, l_rejected, take_no=1, sample_value=331, rating=None, rejected=True, adopt=False,
        )
        _create_take(conn, c.paths, project, l_disabled, take_no=1, sample_value=551, rating=5, adopt=True)

    pid = project["id"]
    lines = client.get(f"/api/v1/projects/{pid}/lines").json()["lines"]
    assert [row["source_id"] for row in lines] == ["001", "002", "003", "004", "005"]
    by_id = {row["id"]: row for row in lines}
    # Playback chooses adopted > best non-rejected > latest (with rejected flag when all rejected).
    assert by_id[l_adopted["id"]]["playback"] == {"id": t_adopted, "take_no": 1, "kind": "adopted", "rejected": False}
    assert by_id[l_unadopted["id"]]["playback"] == {"id": t_best, "take_no": 1, "kind": "best", "rejected": False}
    assert by_id[l_rejected["id"]]["playback"] == {"id": t_rej, "take_no": 1, "kind": "latest", "rejected": True}
    assert by_id[l_ungenerated["id"]]["playback"] is None

    # Before bulk adopt: unadopted preview candidate MUST NOT enter export and MUST NOT overwrite existing adoption.
    export_url = f"/api/v1/projects/{pid}/exports/audio"
    preview_before = client.post(export_url + "/preview", json={}).json()
    assert (preview_before["audio_count"], preview_before["unadopted_count"]) == (1, 3)
    res_before = client.post(export_url, json={"include_verification": True}).json()
    assert res_before["audio_count"] == 1
    assert [item["line_id"] for item in res_before["verification"]["items"]] == [l_adopted["id"]]
    assert [item["take_id"] for item in res_before["verification"]["items"]] == [t_adopted]
    folder_before = Path(res_before["folder"])
    manifest_before = json.loads((folder_before / "manifest.json").read_bytes())
    assert (folder_before / manifest_before["lines"][0]["file"]).read_bytes() == raw_adopted
    assert manifest_before["lines"][1]["file"] is None  # l_unadopted preview is excluded!
    assert _verify_export(res_before, lines=lines)["verified"] is True

    # Bulk adopt via history/apply only adopts unadopted non-rejected preview; existing adoption stays untouched.
    apply_url = f"/api/v1/projects/{pid}/history/apply"
    # Attempting to adopt rejected take via history/apply must be rejected (409).
    bad_rej = client.post(
        apply_url,
        json={"changes": [{"target": "line", "id": l_rejected["id"], "expect": {"adopted_take_id": None}, "set": {"adopted_take_id": t_rej}}]},
    )
    assert bad_rej.status_code == 409

    # Bulk adopt l_unadopted's preview (t_best) without touching l_adopted (which stays t_adopted, not t_alt).
    bulk_adopt = client.post(
        apply_url,
        json={"changes": [{"target": "line", "id": l_unadopted["id"], "expect": {"adopted_take_id": None}, "set": {"adopted_take_id": t_best}}]},
    )
    assert bulk_adopt.status_code == 200
    after_adopt = {row["id"]: row for row in client.get(f"/api/v1/projects/{pid}/lines").json()["lines"]}
    assert after_adopt[l_adopted["id"]]["adopted_take_id"] == t_adopted  # not overwritten by t_alt
    assert after_adopt[l_unadopted["id"]]["adopted_take_id"] == t_best

    # Export now includes both adopted lines in insertion order, with exact byte match.
    lines_after_adopt = client.get(f"/api/v1/projects/{pid}/lines").json()["lines"]
    res_after = client.post(export_url, json={"include_verification": True}).json()
    assert res_after["audio_count"] == 2
    folder_after = Path(res_after["folder"])
    manifest_after = json.loads((folder_after / "manifest.json").read_bytes())
    assert (folder_after / manifest_after["lines"][0]["file"]).read_bytes() == raw_adopted
    assert (folder_after / manifest_after["lines"][1]["file"]).read_bytes() == raw_best
    assert _verify_export(res_after, lines=lines_after_adopt)["verified"] is True

    # Bulk clear both adoptions, then undo cleanly back to (t_adopted, t_best).
    clear_changes = [
        {"target": "line", "id": l_adopted["id"], "expect": {"adopted_take_id": t_adopted}, "set": {"adopted_take_id": None}},
        {"target": "line", "id": l_unadopted["id"], "expect": {"adopted_take_id": t_best}, "set": {"adopted_take_id": None}},
    ]
    assert client.post(apply_url, json={"changes": clear_changes}).status_code == 200
    cleared = {row["id"]: row for row in client.get(f"/api/v1/projects/{pid}/lines").json()["lines"]}
    assert cleared[l_adopted["id"]]["adopted_take_id"] is None
    assert cleared[l_unadopted["id"]]["adopted_take_id"] is None

    undo_changes = [{**ch, "expect": ch["set"], "set": ch["expect"]} for ch in clear_changes]
    assert client.post(apply_url, json={"changes": undo_changes}).status_code == 200
    restored = {row["id"]: row for row in client.get(f"/api/v1/projects/{pid}/lines").json()["lines"]}
    assert restored[l_adopted["id"]]["adopted_take_id"] == t_adopted
    assert restored[l_unadopted["id"]]["adopted_take_id"] == t_best


def test_step4_stale_snapshot_missing_audio_collisions_and_original_vs_reading(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services import export_service

    c = client.app.state.container
    with c.db.transaction() as conn:
        project = repo.create_project(conn, "書き出し境界試験")
        repo.create_character(conn, "akari", "あかり")
        l1 = repo.create_line(
            conn, project["id"], source_id_text="001", order_value=10.0,
            speaker="あかり",
            text="｜海辺《うみべ》の[laugh]朝だ",
            reading="[cheerful]かいへんのあさだよ",
        )
        l2 = repo.create_line(
            conn, project["id"], source_id_text="002", order_value=20.0,
            speaker="あかり",
            text="｜小径《こみち》を歩く",
            reading="こみちをあるくのさ",
        )
        t1_a, p1_a, raw1_a = _create_take(conn, c.paths, project, l1, take_no=1, sample_value=101, frames=4800, adopt=True)
        t1_b, p1_b, raw1_b = _create_take(conn, c.paths, project, l1, take_no=2, sample_value=202, frames=2400, adopt=False)
        t2_a, p2_a, raw2_a = _create_take(conn, c.paths, project, l2, take_no=1, sample_value=303, frames=4800, adopt=True)

    pid = project["id"]
    url = f"/api/v1/projects/{pid}/exports/audio"

    # 1. Stale preview / stale snapshot after adoption change.
    old_lines = client.get(f"/api/v1/projects/{pid}/lines").json()["lines"]
    old_preview = client.post(url + "/preview", json={"per_line_srt": True}).json()
    assert "take001" in old_preview["examples"][0]

    # Export with t1_a first so writeback result_exported is populated.
    first_export = client.post(url, json={"include_verification": True, "per_line_srt": True, "speaker_names": True}).json()
    assert _verify_export(first_export, lines=old_lines)["verified"] is True

    # Change adoption from t1_a -> t1_b.
    assert client.post(f"/api/v1/lines/{l1['id']}/adopt", json={"take_id": t1_b}).status_code == 200
    with c.db.readonly() as conn:
        wb = _result_values(conn, c.paths, [dict(conn.execute("SELECT * FROM lines WHERE id = ?", (l1["id"],)).fetchone())])
        assert wb[l1["id"]]["result_exported"] == ""  # stale export path cleared after adoption change

    # Export now uses current adoption (t1_b), old lines.json snapshot fails verification, new lines.json passes.
    new_lines = client.get(f"/api/v1/projects/{pid}/lines").json()["lines"]
    new_export = client.post(
        url,
        json={"include_verification": True, "per_line_srt": True, "speaker_names": True, "gap_sec": 0.5},
    ).json()
    with pytest.raises(ValueError, match="adoption_snapshot_1"):
        _verify_export(new_export, lines=old_lines)
    assert _verify_export(new_export, lines=new_lines)["verified"] is True

    # Verify byte-for-byte WAV match, original text (NOT reading) in individual/combined SRT & manifest, timing, no extra/missing files.
    folder = Path(new_export["folder"])
    manifest = json.loads((folder / "manifest.json").read_bytes())
    m1, m2 = manifest["lines"]
    assert (folder / m1["file"]).read_bytes() == raw1_b
    assert (folder / m2["file"]).read_bytes() == raw2_a
    assert (folder / m1["file"]).read_bytes() != raw1_a
    assert m1["text"] == "｜海辺《うみべ》の[laugh]朝だ"
    assert "かいへん" not in (folder / "manifest.json").read_text(encoding="utf-8")
    assert "あるくのさ" not in (folder / "manifest.json").read_text(encoding="utf-8")
    srt1 = (folder / m1["srt_file"]).read_bytes()
    srt2 = (folder / m2["srt_file"]).read_bytes()
    assert srt1 == "1\r\n00:00:00,000 --> 00:00:00,050\r\nあかり：海辺の朝だ\r\n\r\n".encode()
    assert srt2 == "1\r\n00:00:00,000 --> 00:00:00,100\r\nあかり：小径を歩く\r\n\r\n".encode()
    combined_srt = (folder / manifest["combined_srt"]).read_bytes()
    assert combined_srt == (
        "1\r\n00:00:00,000 --> 00:00:00,050\r\nあかり：海辺の朝だ\r\n\r\n"
        "2\r\n00:00:00,550 --> 00:00:00,650\r\nあかり：小径を歩く\r\n\r\n"
    ).encode()
    expected_files = {
        m1["file"], m1["srt_file"], m2["file"], m2["srt_file"],
        manifest["combined_wav"], manifest["combined_srt"], "manifest.json", "manifest.csv",
    }
    assert {p.name for p in folder.iterdir()} == expected_files
    with (folder / "manifest.csv").open(encoding="utf-8-sig", newline="") as f:
        csv_rows = list(csv.reader(f))
        assert len(csv_rows) == 3
        assert csv_rows[1][csv_rows[0].index("text")] == "｜海辺《うみべ》の[laugh]朝だ"
        assert csv_rows[2][csv_rows[0].index("text")] == "｜小径《こみち》を歩く"

    # 2. Same-second destination folder collision adds _2 suffix and keeps prior export untouched.
    class _FixedDatetime:
        @staticmethod
        def now(tz=None):
            from datetime import datetime

            return datetime(2026, 12, 13, 13, 30, 0, tzinfo=tz)

        @staticmethod
        def fromisoformat(value: str):
            from datetime import datetime

            return datetime.fromisoformat(value)

    dest = tmp_path / "same-second"
    dest.mkdir()
    monkeypatch.setattr(export_service, "datetime", _FixedDatetime)
    exp_a = client.post(url, json={"folder": str(dest)}).json()
    exp_b = client.post(url, json={"folder": str(dest)}).json()
    assert Path(exp_a["folder"]).name == "書き出し境界試験_20261213_133000"
    assert Path(exp_b["folder"]).name == "書き出し境界試験_2_20261213_133000"
    assert (Path(exp_a["folder"]) / "manifest.json").is_file()
    assert (Path(exp_b["folder"]) / "manifest.json").is_file()

    # Case-insensitive per-file collision appends _2 and keeps .srt paired without collision.
    from datetime import datetime

    from app.domain.filenames import NameContext
    from app.services.export_service import _audio_name

    used: set[str] = set()
    ctx = NameContext(datetime(2026, 12, 13), "p001", "作品", 1, "001", "aki", 1, "", "", False, False, "挨拶")
    first_wav = _audio_name(dest, "{order}_Line", ctx, used)
    second_wav = _audio_name(dest, "{order}_line", ctx, used)
    assert first_wav == "0001_Line.wav"
    assert second_wav == "0001_line_2.wav"
    assert Path(first_wav).with_suffix(".srt").name != Path(second_wav).with_suffix(".srt").name

    # 3. Missing adopted WAV file stops cleanly before creating any export folder or history.
    p2_a.unlink()
    folders_before = set(dest.iterdir())
    with c.db.readonly() as conn:
        exports_before = conn.execute("SELECT COUNT(*) FROM exports").fetchone()[0]
    for endpoint in (url + "/preview", url):
        missing = client.post(endpoint, json={"folder": str(dest)})
        assert missing.status_code == 400
        assert missing.json()["error"]["code"] == "export_take_unavailable"
        assert missing.json()["error"]["params"] == {"line": "002"}
    assert set(dest.iterdir()) == folders_before
    with c.db.readonly() as conn:
        assert conn.execute("SELECT COUNT(*) FROM exports").fetchone()[0] == exports_before
