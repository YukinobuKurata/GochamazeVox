"""診断と整理 (docs/STAGE6.md CO-1)."""
from __future__ import annotations

import os
import time

from app.db.database import new_id, utc_now_iso
from app.services.repo import create_project
from app.services.take_files import insert_take


def test_usage_integrity_cache_log_and_report(client, data_dir):
    c = client.app.state.container
    with c.db.transaction() as conn:
        project = create_project(conn, "診断")
        folder = c.paths.projects_dir / project["folder_name"] / "takes"
        folder.mkdir(parents=True, exist_ok=True)
        line_id = new_id()
        now = utc_now_iso()
        conn.execute(
            "INSERT INTO lines (id, project_id, source_id_text, match_key, order_value, created_at, updated_at) "
            "VALUES (?, ?, '1', 'k1', 1, ?, ?)", (line_id, project["id"], now, now))
        for take_no, name in enumerate(("there.wav", "gone.wav"), start=1):
            insert_take(
                conn, line_id=line_id, take_no=take_no, file_rel_path=f"projects/{project['folder_name']}/takes/{name}",
                duration_sec=1, sample_rate=48000, seed=1, base_seed=1, candidate_index=0, fingerprint="f",
                fingerprint_parts={}, conditions={}, job_id=None, created_at=now, location="local", gpu_name=None,
                task_id=None)
    (folder / "there.wav").write_bytes(b"x" * 10)
    (folder / "stray.wav").write_bytes(b"y" * 7)

    usage = client.get("/api/v1/diagnostics/usage").raise_for_status().json()
    projects = next(f for f in usage["folders"] if f["name"] == "projects")
    assert projects["bytes"] >= 17 and usage["db_bytes"] > 0

    check = client.get("/api/v1/diagnostics/integrity").raise_for_status().json()
    assert check["missing_takes"] == 1 and check["missing_take_examples"][0]["file"] == "gone.wav"
    assert check["unknown_files"] == 1 and check["unknown_bytes"] == 7
    assert check["ok"] is False
    assert (folder / "stray.wav").is_file()  # read-only: nothing is removed

    old = c.paths.cache_dir / "import-old"
    old.mkdir(parents=True)
    (old / "a.bin").write_bytes(b"z" * 5)
    past = time.time() - 7200
    os.utime(old, (past, past))
    fresh = c.paths.cache_dir / "import-new"
    fresh.mkdir()
    cleared = client.post("/api/v1/diagnostics/cache/clear").raise_for_status().json()
    assert cleared == {"freed_bytes": 5, "removed": 1, "kept": 1}
    assert not old.exists() and fresh.exists()

    (c.paths.logs_dir / "backend.log").write_text("one\ntwo\nthree\n", encoding="utf-8")
    assert client.get("/api/v1/diagnostics/log", params={"lines": 2}).json()["lines"] == ["two", "three"]

    report = client.post("/api/v1/diagnostics/report").raise_for_status().json()
    text = open(report["path"], encoding="utf-8").read()
    assert "GochamazeVox diagnostics" in text and '"missing_takes": 1' in text and "three" in text


def test_reveal_only_what_this_app_wrote(client, tmp_path, monkeypatch):
    from app.services import outputs

    opened = []
    monkeypatch.setattr(outputs.subprocess, "Popen", lambda argv, shell: opened.append(argv))
    monkeypatch.setattr(outputs.os, "name", "nt")
    stranger = tmp_path / "secret.txt"
    stranger.write_text("x", encoding="utf-8")
    assert client.post("/api/v1/system/reveal", json={"path": str(stranger)}).status_code == 404
    report = client.post("/api/v1/diagnostics/report").raise_for_status().json()
    assert client.post("/api/v1/system/reveal", json={"path": report["path"]}).status_code == 200
    assert opened and opened[-1][1].startswith("/select,")
    assert opened == [opened[-1]]
    assert client.post("/api/v1/diagnostics/open-folder", json={"name": "../secrets"}).status_code == 404
