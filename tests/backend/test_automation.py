"""End-to-end checks with isolated SQLite and the synthetic worker."""
from __future__ import annotations

import pytest
from test_generation import make_client, setup_project, wait_idle  # noqa: F401
from test_mcp import AppThroughTestClient, Server, Tools, tool
from test_sync_google import gclient, sheet  # noqa: F401

from app.local_client import Client


def call(server, name, /, **arguments):
    data, failed = tool(server, name, **arguments)
    assert not failed, data
    return data


def test_transport_and_scope(make_client):  # noqa: F811
    for url in ("http://localhost:8766", "http://127.0.0.1:8766@other", "https://example.com"):
        with pytest.raises(ValueError):
            Client(url)
    client = make_client()
    pid, (line,) = setup_project(client, [{}])
    other, (line2,) = setup_project(client, [{}], with_character=False)
    server = Server(Tools(AppThroughTestClient(client)))
    assert "data_dir" not in call(server, "get_app_info")
    speaker = call(server, "list_speakers")[0]
    assert call(server, "get_speaker", speaker_id=speaker["id"])["ref_sets"][0]["clips"] == 1
    assert call(server, "get_project", project_id=pid)["ungenerated"] == 1
    assert call(server, "get_line", project_id=pid, line_id=line)["id"] == line
    assert tool(server, "get_line", project_id=pid, line_id=line2)[1]
    job = call(server, "generate", project_id=pid, line_ids=[line], count=1)["job_ids"][0]
    call(server, "generate", project_id=other, line_ids=[line2], count=1)
    wait_idle(client)
    assert [j["id"] for j in call(server, "list_jobs", project_id=pid)] == [job]
    assert call(server, "get_job", job_id=job)["remaining"] == 0
    take = call(server, "list_takes", line_id=line)[0]
    assert "seed" in call(server, "get_take", line_id=line, take_id=take["id"])


def test_replay_total_and_preview_conflict(make_client):  # noqa: F811
    from concurrent.futures import ThreadPoolExecutor

    c = make_client()
    pid, ids = setup_project(c, [{}, {}, {"generate": False}])
    s = Server(Tools(AppThroughTestClient(c)))
    args = dict(project_id=pid, line_ids=ids, count=3)
    for invalid_ids in ([], [ids[0], ids[0]], [ids[0], "missing"]):
        bad = {**args, "line_ids": invalid_ids}
        assert tool(s, "preview_generation", **bad)[1]
        assert c.post("/api/v1/generation/preview", json=bad).status_code in (404, 422)
    preview = call(s, "preview_generation", **args)
    assert preview["total"] == 6 and not call(s, "list_jobs")
    req = dict(**args, preview_token=preview["preview_token"], request_id="demo")
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(lambda _: call(s, "generate", **req), range(2))
    assert a == b and len(a["job_ids"]) == 2 and a["skipped_line_ids"] == [ids[-1]]
    wait_idle(c)
    assert [r["takes"] for r in call(s, "list_lines", project_id=pid)] == [3, 3, 0]
    assert call(s, "get_request", request_id="demo")["job_ids"] == a["job_ids"]
    assert tool(s, "generate", **{**req, "count": 2})[1]
    assert tool(s, "generate", **{**req, "request_id": "other"})[1]
    assert call(s, "generate", **args, mode="total", request_id="topup")["job_ids"] == []
    assert tool(s, "generate", **args, location="colab")[1]
    c.patch(f"/api/v1/lines/{ids[0]}", json={"reading": "別の読み"}).raise_for_status()
    assert tool(s, "generate", **{**req, "request_id": "changed"})[1]


def test_partial_retry_and_cancel(make_client, monkeypatch):  # noqa: F811
    from pathlib import Path

    from app.engine.client import WorkerCrashed

    c = make_client()
    pid, ids = setup_project(c, [{}])
    s = Server(Tools(AppThroughTestClient(c)))
    gen = c.app.state.container.generation
    runner = gen.runners["local"]
    runner.chunk_size = 2
    run = runner.run
    sizes = []

    def fail_second(task, *args, **kwargs):
        sizes.append(task["count"])
        if len(sizes) == 2:
            raise WorkerCrashed()
        return run(task, *args, **kwargs)

    monkeypatch.setattr(runner, "run", fail_second)
    args = dict(project_id=pid, line_ids=ids, count=3, request_id="partial", base_seed=42)
    job = call(s, "generate", **args)["job_ids"][0]
    wait_idle(c)
    state = call(s, "get_job", job_id=job)
    assert state["remaining"] == 1 and state["error_code"] == "worker_crashed", state
    before = {t["path"]: Path(t["path"]).read_bytes() for t in call(s, "list_takes", line_id=ids[0])}
    assert len(before) == 2
    assert tool(s, "retry_job", project_id="other", job_id=job)[1]
    call(s, "retry_job", project_id=pid, job_id=job)
    wait_idle(c)
    assert sizes == [2, 1, 1]
    assert all(Path(p).read_bytes() == data for p, data in before.items())
    assert len(call(s, "list_takes", line_id=ids[0])) == 3
    gen.pause()
    new = call(s, "generate", **{**args, "request_id": "next"})["job_ids"][0]
    assert call(s, "preview_generation", project_id=pid, line_ids=ids, count=5, mode="total")["total"] == 0
    call(s, "cancel_job", project_id=pid, job_id=new)
    assert call(s, "get_job", job_id=new)["status"] == "canceled"
    assert tool(s, "retry_job", project_id=pid, job_id=new)[1]


def test_upgrade_and_restore_copy(tmp_path):
    from app.db.database import Database
    from app.db.migrations import MIGRATIONS, migrate
    from app.services.repo import create_project

    db = Database(tmp_path / "app.sqlite3")
    folder = tmp_path / "backup"
    migrate(db, folder, MIGRATIONS[:8])
    with db.transaction() as conn:
        pid = create_project(conn, "before")["id"]
    assert migrate(db, folder)[0] == 9
    restored = Database(next(folder.glob("*.sqlite3")))
    assert restored.user_version() == 8
    for source in (db, restored):
        with source.readonly() as conn:
            assert conn.execute("SELECT id FROM projects").fetchone()[0] == pid
    assert not migrate(db, folder)



def reviewed(s, name, /, **kwargs):
    before = call(s, name, **kwargs)
    assert "changes" in before
    return call(s, name, preview_token=before["preview_token"], **kwargs)


def test_reviewed_operations(tmp_path, make_client):  # noqa: F811
    from test_sync_csv import HEADER, ROWS, write_csv

    c = make_client()
    s = Server(Tools(AppThroughTestClient(c)))
    setup_project(c, [])
    pid = reviewed(s, "create_project", name="図書室")["project_id"]
    p = {"project_id": pid}
    path = tmp_path / "source.csv"
    write_csv(path, HEADER, ROWS[:1])
    reviewed(s, "set_source", **p, kind="csv", locator=str(path))
    preview = call(s, "preview_update_from_source", **p)
    write_csv(path, HEADER, ROWS[:2])
    assert tool(s, "apply_update_from_source", **p, preview_id=preview["preview_id"])[1]
    assert not call(s, "list_lines", **p)
    preview = call(s, "preview_update_from_source", **p)
    call(s, "apply_update_from_source", **p, preview_id=preview["preview_id"])
    ids = reviewed(s, "add_lines", **p, text="あかり：山道を歩く")["ids"]
    lid = ids[0]
    assert call(s, "preview_reading", line_id=lid)["text"] == "山道を歩く"
    assert any(d["id"] == pid for d in call(s, "list_dictionary_entries"))
    entry = {"dictionary_id": pid, "surface": "山道", "reading": "やまみち"}
    diff = call(s, "add_dictionary_entry", **entry)
    assert diff["changes"]["impact"]["count"] == 1
    assert not call(s, "list_dictionary_entries", dictionary_id=pid)
    call(s, "add_dictionary_entry", **entry, preview_token=diff["preview_token"])
    assert "やまみち" in call(s, "preview_reading", line_id=lid)["text"]
    rows = call(s, "list_lines", **p)
    edit = [{"line_id": r["id"], "changes": {"reading": "よみ"}} for r in rows]
    token = call(s, "update_lines", **p, edits=edit)["preview_token"]
    c.patch(f"/api/v1/lines/{lid}", json={"reading": "べつ"}).raise_for_status()
    assert tool(s, "update_lines", **p, edits=edit, preview_token=token)[1]
    assert call(s, "list_lines", **p)[0]["reading"] == rows[0]["reading"]
    reviewed(s, "update_lines", **p, edits=edit)
    after = call(s, "list_lines", **p)
    assert [r["text"] for r in rows] == [r["text"] for r in after]
    assert all(r["reading"] == "よみ" for r in after)
    call(s, "generate", **p, line_ids=ids, count=1)
    wait_idle(c)
    tid = call(s, "list_takes", line_id=lid)[0]["id"]
    call(s, "adopt_take", line_id=lid, take_id=tid)
    assert call(s, "reject_take", take_id=tid, rejected=True)["changes"]["clears_adoption"]
    assert call(s, "list_takes", line_id=lid)[0]["adopted"]
    reviewed(s, "reject_take", take_id=tid, rejected=True)
    assert call(s, "list_takes", line_id=lid)[0]["rejected"]
    assert call(s, "list_takes", line_id=lid)[0]["file_deleted"] is False
    assert next(r for r in call(s, "list_lines", **p) if r["id"] == lid)["rejected"] == 1
    c.post(f"/api/v1/lines/{lid}/takes/delete-rejected").raise_for_status()
    assert call(s, "list_takes", line_id=lid)[0]["file_deleted"] is True
    missing_export, failed = tool(s, "preview_export_audio", project_id="missing")
    assert failed and missing_export == {"status": 404, "error": "not_found"}
    activities = c.get(f"/api/v1/projects/{pid}/activity").json()
    assert "山道" not in str(activities)
    assert sum(row["action"] == "entry" for row in activities) == 1


@pytest.mark.parametrize("kind", ["csv", "xlsx", "ods", "google"])
def test_source_review_matrix(gclient, sheet, kind, tmp_path):  # noqa: F811
    import zipfile

    import openpyxl
    from test_sync_csv import HEADER, ROWS, write_csv
    from test_sync_google import URL
    from test_sync_xlsx_ods import ODS_CONTENT

    path = tmp_path / ("台本." + kind)
    s = Server(Tools(AppThroughTestClient(gclient)))
    p = {"project_id": reviewed(s, "create_project", name="外部台本")["project_id"]}
    source = dict(**p, kind=kind, locator=URL if kind == "google" else str(path),
                  tab_name="" if kind == "csv" else "第1話")

    def write(value, duplicate=False):
        rows = [list(r) for r in ROWS[:2]]
        rows[0][5] = value
        if duplicate:
            rows[1][0] = "1"
        if kind == "google":
            sheet.values = [HEADER, *rows]
        elif kind == "csv":
            write_csv(path, HEADER, rows)
        elif kind == "xlsx":
            book = openpyxl.Workbook()
            book.active.title = "第1話"
            for row in (HEADER, *rows):
                book.active.append(row)
            book.save(path)
            book.close()
        else:
            xml = ODS_CONTENT.replace("一行目", value)
            if duplicate:
                xml = xml.replace('office:value="2" table:formula', 'office:value="1" table:formula').replace(
                    '<text:p>2</text:p>', '<text:p>1</text:p>')
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
                archive.writestr("content.xml", xml)

    write("重複", duplicate=True)
    checked = call(s, "set_source", **source)
    assert any(i["code"] == "id_duplicate" for i in checked["changes"]["issues"])
    write("元の文")
    assert tool(s, "set_source", **source, preview_token=checked["preview_token"])[1]
    reviewed(s, "set_source", **source)
    first = call(s, "preview_update_from_source", **p)
    assert len(first["new"]) == 2
    call(s, "apply_update_from_source", **p, preview_id=first["preview_id"])
    same = call(s, "preview_update_from_source", **p)
    assert not same["new"] and not same["changes"] and not same["conflicts"]
    line = call(s, "list_lines", **p)[0]
    reviewed(s, "update_lines", **p, edits=[{"line_id": line["id"], "changes": {"text": "アプリの文"}}])
    write("競合")
    conflict = call(s, "preview_update_from_source", **p)
    assert len(conflict["conflicts"]) == 1
    assert tool(s, "apply_update_from_source", **p, preview_id=conflict["preview_id"])[1]
    conflict = call(s, "preview_update_from_source", **p)
    choices = {conflict["conflicts"][0]["conflict_id"]: "source"}
    write("確認後の変更")
    assert tool(s, "apply_update_from_source", **p, preview_id=conflict["preview_id"], choices=choices)[1]
    assert call(s, "list_lines", **p)[0]["text"] == "アプリの文"
    final = call(s, "preview_update_from_source", **p)
    call(s, "apply_update_from_source", **p, preview_id=final["preview_id"],
         choices={final["conflicts"][0]["conflict_id"]: "source"})
    assert call(s, "list_lines", **p)[0]["text"].startswith("確認後の変更")
    assert not sheet.requests  # No writes even for Google.


def test_schema9_backup_failure_and_rollback(tmp_path, monkeypatch):
    from app.db.database import Database
    from app.db.migrations import MIGRATIONS, Migration, migrate
    from app.services.repo import create_project

    db = Database(tmp_path / "app.sqlite3")
    folder = tmp_path / "backup"
    migrate(db, folder, MIGRATIONS[:8])
    with db.transaction() as conn:
        pid = create_project(conn, "preserve")["id"]

    def no_backup(*_):
        raise PermissionError("backup")

    with monkeypatch.context() as scoped:
        scoped.setattr(db, "backup_to", no_backup)
        with pytest.raises(PermissionError):
            migrate(db, folder)
        assert db.user_version() == 8

    def interrupted(conn):
        MIGRATIONS[8].apply(conn)
        raise RuntimeError("interrupted")

    with pytest.raises(RuntimeError, match="interrupted"):
        migrate(db, folder, (*MIGRATIONS[:8], Migration(9, "interrupted", interrupted)))
    assert db.user_version() == 8
    with db.readonly() as conn:
        assert conn.execute("SELECT id FROM projects").fetchone()[0] == pid
        assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name IN ('activity','generation_requests')").fetchone()
    assert migrate(db, tmp_path / "retry") == [9]


def test_verified_generation_stops_on_asset_or_setting_change(make_client, tmp_path):  # noqa: F811
    c = make_client()
    pid, (line,) = setup_project(c, [{}])
    s = Server(Tools(AppThroughTestClient(c)))
    args = {"project_id": pid, "line_ids": [line], "count": 1}
    preview = call(s, "preview_generation", **args)
    assert preview["lines"][0]["reference_clips"] == 1
    container = c.app.state.container
    ref = container.paths.characters_dir / "akari/refs/a.wav"
    missing = tmp_path / "temporary-fixture.wav"
    ref.rename(missing)
    assert call(s, "preview_generation", **args)["lines"][0]["error"] == "ref_not_found"
    assert tool(s, "generate", **args, request_id="missing", preview_token=preview["preview_token"])[1]
    assert tool(s, "generate", **args, request_id="missing")[1]
    assert not call(s, "list_jobs")
    missing.rename(ref)
    container.generation.pause()
    issued = call(s, "generate", **args, request_id="queued", preview_token=preview["preview_token"])
    c.patch(f"/api/v1/lines/{line}", json={"reading": "変更後"}).raise_for_status()
    container.generation.resume()
    wait_idle(c)
    assert call(s, "get_job", job_id=issued["job_ids"][0])["error_code"] == "preview_changed"
    assert not call(s, "list_takes", line_id=line)


def test_expired_and_changed_dictionary_review(make_client, monkeypatch):  # noqa: F811
    import time

    c = make_client()
    pid, (line,) = setup_project(c, [{"text": "朝露"}])
    s = Server(Tools(AppThroughTestClient(c)))
    entry = {"dictionary_id": pid, "surface": "朝露", "reading": "あさつゆ"}
    preview = call(s, "add_dictionary_entry", **entry)
    assert preview["changes"]["dictionary"]["kind"] == "project"
    args = {**entry, "preview_token": preview["preview_token"]}
    now = time.time()
    with monkeypatch.context() as scoped:
        scoped.setattr("app.services.review.time.time", lambda: now + 1000)
        assert tool(s, "add_dictionary_entry", **args)[1]
    c.patch(f"/api/v1/lines/{line}", json={"text": "別の文"}).raise_for_status()
    assert tool(s, "add_dictionary_entry", **args)[1]
    assert not call(s, "list_dictionary_entries", dictionary_id=pid)


def test_preview_quote_matrix_and_rejected_visibility(make_client):  # noqa: F811
    from test_generation import container, takes_of

    c = make_client()
    pid, ids = setup_project(c, [
        {"text": "既存0"},
        {"text": "既存2"},
        {"text": "待機2"},
        {"text": "生成中"},
        {"text": "未削除ボツ2"},
        {"text": "削除済みボツ2"},
        {"text": "対象外", "generate": 0},
    ])
    l_zero, l_two, l_queued, l_running, l_rej_kept, l_rej_del, l_disabled = ids
    s = Server(Tools(AppThroughTestClient(c)))

    # 2 takes on l_two, l_rej_kept, l_rej_del; reject l_rej_kept & l_rej_del; delete files only on l_rej_del.
    c.post("/api/v1/generation/jobs", json={"project_id": pid, "line_ids": [l_two, l_rej_kept, l_rej_del], "count": 2}).raise_for_status()
    wait_idle(c)
    for lid in (l_rej_kept, l_rej_del):
        for tk in takes_of(c, lid):
            c.patch(f"/api/v1/takes/{tk['id']}", json={"rejected": True}).raise_for_status()
    c.post(f"/api/v1/lines/{l_rej_del}/takes/delete-rejected").raise_for_status()

    # 1 saved take + 1 active running job (requested=2, done=1) on l_running; 2 queued on l_queued.
    c.post("/api/v1/generation/jobs", json={"project_id": pid, "line_ids": [l_running], "count": 1}).raise_for_status()
    wait_idle(c)
    c.post("/api/v1/generation/pause").raise_for_status()
    c.post("/api/v1/generation/jobs", json={"project_id": pid, "line_ids": [l_queued], "count": 2}).raise_for_status()
    running_job = c.post("/api/v1/generation/jobs", json={"project_id": pid, "line_ids": [l_running], "count": 2}).json()["job_ids"][0]
    with container(c).db.transaction() as conn:
        conn.execute("UPDATE generation_jobs SET status='running', done_count=1 WHERE id=?", (running_job,))

    jobs_before = len(call(s, "list_jobs", project_id=pid))
    ungen_ids = [row["id"] for row in call(s, "list_lines", project_id=pid, filter="ungenerated")]
    assert ungen_ids == [l_zero, l_queued, l_rej_del]

    p_ungen_total = call(s, "preview_generation", project_id=pid, line_ids=ungen_ids, count=3, mode="total")
    p_all_total = call(s, "preview_generation", project_id=pid, line_ids=ids, count=3, mode="total")
    p_all_add = call(s, "preview_generation", project_id=pid, line_ids=ids, count=3, mode="add")

    # Previews must never create jobs.
    assert len(call(s, "list_jobs", project_id=pid)) == jobs_before

    def by_id(pv):
        return {item["line_id"]: item for item in pv["lines"]}

    u_map, t_map, a_map = by_id(p_ungen_total), by_id(p_all_total), by_id(p_all_add)

    # 既存2本: ungenerated+total=0 (excluded), all+total=1, add=3.
    assert l_two not in u_map
    assert t_map[l_two]["existing"] == 2 and t_map[l_two]["adoptable"] == 2 and t_map[l_two]["add"] == 1
    assert a_map[l_two]["add"] == 3

    # 待機2本: total=3 -> +1, no double count.
    assert u_map[l_queued]["pending"] == 2 and u_map[l_queued]["add"] == 1
    assert t_map[l_queued]["pending"] == 2 and t_map[l_queued]["add"] == 1

    # 生成中 (1 done take saved + 1 remaining in running job): existing=1, pending=1 -> total=3 adds 1 (not 0 or 2).
    assert t_map[l_running]["existing"] == 1 and t_map[l_running]["pending"] == 1 and t_map[l_running]["add"] == 1

    # 未削除ボツ2本: existing=2 (existing spec), rejected=2, adoptable=0, excluded from ungenerated, all+total adds 1.
    assert l_rej_kept not in u_map
    assert t_map[l_rej_kept]["existing"] == 2 and t_map[l_rej_kept]["rejected"] == 2
    assert t_map[l_rej_kept]["adoptable"] == 0 and t_map[l_rej_kept]["add"] == 1

    # 削除済みボツ2本: existing=0, rejected=0, adoptable=0, included in ungenerated, adds 3.
    assert u_map[l_rej_del]["existing"] == 0 and u_map[l_rej_del]["rejected"] == 0 and u_map[l_rej_del]["add"] == 3

    # 生成対象外: disabled, add=0 even in mode=add.
    assert t_map[l_disabled]["skip"] == "disabled" and t_map[l_disabled]["add"] == 0
    assert a_map[l_disabled]["skip"] == "disabled" and a_map[l_disabled]["add"] == 0
    assert p_ungen_total["total"] == 7 and p_all_total["total"] == 10 and p_all_add["total"] == 18

    # Empty project (0 lines) and empty request/token validation.
    empty_pid, _ = setup_project(c, [], with_character=False)
    assert call(s, "list_lines", project_id=empty_pid, filter="ungenerated") == []
    assert tool(s, "generate", project_id=pid, line_ids=[l_zero], count=1, request_id="")[1]
    assert tool(s, "generate", project_id=pid, line_ids=[l_zero], count=1, preview_token="")[1]
    assert tool(s, "get_request", request_id="")[1]

    # Clean up synthetic running job before TestClient exits.
    with container(c).db.transaction() as conn:
        conn.execute("UPDATE generation_jobs SET status='canceled' WHERE project_id=?", (pid,))


def test_preview_changed_blocks_retry_and_stale_conditions(make_client, monkeypatch):  # noqa: F811
    from test_generation import container, takes_of

    from app.engine.client import WorkerCrashed

    c = make_client()
    pid, (l_script, l_read, l_asset, l_setting) = setup_project(c, [
        {"text": "元の台本", "reading": "固定のよみ"},
        {"text": "朝露"},
        {"text": "素材変更"},
        {"text": "設定変更"},
    ])
    other_pid, _ = setup_project(c, [{}], with_character=False)
    s = Server(Tools(AppThroughTestClient(c)))

    class LegacyClient(AppThroughTestClient):
        def call(self, method, path, body=None):
            res = super().call(method, path, body)
            if path == "/app/info":
                res = {**res, "automation": [a for a in res["automation"] if a != "job_query"]}
            return res

    legacy_s = Server(Tools(LegacyClient(c)))

    # 1. Script text change invalidates preview_token even when reading is non-empty.
    pv_script = call(s, "preview_generation", project_id=pid, line_ids=[l_script], count=1, mode="total")
    c.patch(f"/api/v1/lines/{l_script}", json={"text": "改訂後の台本"}).raise_for_status()
    err_body, is_err = tool(s, "generate", project_id=pid, line_ids=[l_script], count=1, mode="total",
                            request_id="req-script", preview_token=pv_script["preview_token"])
    assert is_err and err_body["status"] == 409

    # 2. Reading (dictionary), asset (new ref clip), and settings (model_kind) changes after enqueue -> preview_changed.
    c.post("/api/v1/generation/pause").raise_for_status()
    pv_batch = call(s, "preview_generation", project_id=pid, line_ids=[l_read, l_asset, l_setting], count=2, mode="total")
    issued = call(s, "generate", project_id=pid, line_ids=[l_read, l_asset, l_setting], count=2, mode="total",
                  request_id="req-stale", preview_token=pv_batch["preview_token"])
    j_read, j_asset, j_setting = issued["job_ids"]

    # Add project dictionary entry affecting l_read.
    d_prev = call(s, "add_dictionary_entry", dictionary_id=pid, surface="朝露", reading="あさつゆ")
    call(s, "add_dictionary_entry", dictionary_id=pid, surface="朝露", reading="あさつゆ",
         preview_token=d_prev["preview_token"])
    # Active queues reject API changes. Simulate stale settings from an older app
    # directly in this fixture so the second line of defense is still exercised.
    change = c.patch("/api/v1/settings", json={"model_kind": "int8"})
    assert change.status_code == 409 and change.json()["error"]["code"] == "model_settings_busy"
    with container(c).db.transaction() as conn:
        conn.execute("UPDATE app_settings SET value_json=? WHERE key='model_normal_path'", ('"changed.safetensors"',))
    # Swap reference clip asset on character.
    ref2 = container(c).paths.characters_dir / "akari" / "refs" / "b.wav"
    ref2.write_bytes(b"RIFF")
    with container(c).db.transaction() as conn:
        set_id = conn.execute("SELECT id FROM ref_sets LIMIT 1").fetchone()[0]
        conn.execute("UPDATE ref_clips SET file_rel_path='characters/akari/refs/b.wav', sha256='sha-b' WHERE ref_set_id=?", (set_id,))

    c.post("/api/v1/generation/resume").raise_for_status()
    wait_idle(c)

    gui_jobs = {j["id"]: j for j in c.get("/api/v1/generation/jobs?active=false").json()}
    for jid in (j_read, j_asset, j_setting):
        q_job = call(s, "get_job", job_id=jid)
        l_job = call(legacy_s, "get_job", job_id=jid)
        assert q_job["status"] == "failed" and q_job["error_code"] == "preview_changed"
        assert q_job["can_retry"] is False
        assert l_job["can_retry"] is False
        assert gui_jobs[jid]["can_retry"] is False
        # Direct retry rejected on BOTH MCP/CLI API and GUI API.
        mcp_err, failed = tool(s, "retry_job", project_id=pid, job_id=jid)
        assert failed and mcp_err["status"] == 409 and mcp_err["error"]["error"]["code"] == "preview_changed"
        gui_resp = c.post(f"/api/v1/generation/jobs/{jid}/retry")
        assert gui_resp.status_code == 409 and gui_resp.json()["error"]["code"] == "preview_changed"
        # Wrong project_id rejected with 404.
        wrong_proj, failed = tool(s, "retry_job", project_id=other_pid, job_id=jid)
        assert failed and wrong_proj["status"] == 404
    assert not takes_of(c, l_read) and not takes_of(c, l_asset) and not takes_of(c, l_setting)

    # 3. Partial transient failure followed by edit before retry -> can_retry becomes False & retry blocked.
    runner = container(c).generation.runners["local"]
    runner.chunk_size = 1
    orig_run = runner.run
    calls_n = 0

    def fail_second(task, *args, **kwargs):
        nonlocal calls_n
        calls_n += 1
        if calls_n == 2:
            raise WorkerCrashed()
        return orig_run(task, *args, **kwargs)

    monkeypatch.setattr(runner, "run", fail_second)
    pv_part = call(s, "preview_generation", project_id=pid, line_ids=[l_script], count=2, mode="total")
    part_job = call(s, "generate", project_id=pid, line_ids=[l_script], count=2, mode="total",
                    request_id="req-part", preview_token=pv_part["preview_token"])["job_ids"][0]
    wait_idle(c)
    assert call(s, "get_job", job_id=part_job)["can_retry"] is True
    assert next(j for j in c.get("/api/v1/generation/jobs").json() if j["id"] == part_job)["can_retry"] is True
    c.patch(f"/api/v1/lines/{l_script}", json={"reading": "途中で変更"}).raise_for_status()
    assert call(s, "get_job", job_id=part_job)["can_retry"] is False
    assert next(j for j in c.get("/api/v1/generation/jobs").json() if j["id"] == part_job)["can_retry"] is False
    mcp_err, failed = tool(s, "retry_job", project_id=pid, job_id=part_job)
    assert failed and mcp_err["status"] == 409 and mcp_err["error"]["error"]["code"] == "preview_changed"
    assert c.post(f"/api/v1/generation/jobs/{part_job}/retry").status_code == 409
    assert len(takes_of(c, l_script)) == 1

    # 4. Synthetic Colab failed jobs (no real Colab): CLI/MCP can_retry=False & local_jobs_only; GUI respects preview_changed.
    with container(c).db.transaction() as conn:
        conn.execute(
            "INSERT INTO generation_jobs (id, project_id, kind, line_id, requested_count, done_count, options_json, status, error_code, queue_order, created_at) "
            "VALUES ('colab-transient', ?, 'line', ?, 2, 0, '{\"location\":\"colab\"}', 'failed', 'colab_incomplete', 900, '2026-12-13T00:00:00Z')",
            (pid, l_script),
        )
        conn.execute(
            "INSERT INTO generation_jobs (id, project_id, kind, line_id, requested_count, done_count, options_json, status, error_code, queue_order, created_at) "
            "VALUES ('colab-stale', ?, 'line', ?, 2, 0, '{\"location\":\"colab\"}', 'failed', 'preview_changed', 901, '2026-12-13T00:00:00Z')",
            (pid, l_script),
        )
    for colab_id in ("colab-transient", "colab-stale"):
        assert call(s, "get_job", job_id=colab_id)["can_retry"] is False
        assert call(legacy_s, "get_job", job_id=colab_id)["can_retry"] is False
        err_r, failed_r = tool(s, "retry_job", project_id=pid, job_id=colab_id)
        assert failed_r and err_r["status"] == 409 and err_r["error"]["error"]["code"] == "local_jobs_only"
        err_c, failed_c = tool(s, "cancel_job", project_id=pid, job_id=colab_id)
        assert failed_c and err_c["status"] == 409 and err_c["error"]["error"]["code"] == "local_jobs_only"
    gui_map = {j["id"]: j for j in c.get("/api/v1/generation/jobs").json()}
    assert gui_map["colab-transient"]["can_retry"] is True
    assert gui_map["colab-stale"]["can_retry"] is False
    assert c.post("/api/v1/generation/jobs/colab-stale/retry").status_code == 409
