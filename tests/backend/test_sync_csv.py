from __future__ import annotations

import csv
import io
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.db.database import loads_json, new_id, utc_now_iso
from app.services import repo, sync_service

HEADER = ["ID", "並び順", "生成", "話者", "声質", "セリフ", "読み上げ", "参照の組", "演技指示", "話速", "シード", "シーン", "カット"]
ROWS = [
    ["1", "10", "", "あかり", "", "おはよう！", "[cheerful]おはよう！", "", "明るく", "", "", "朝の公園", "1"],
    ["2", "20", "", "うき", "", "ねえ。", "<whisper>ねえ。</whisper>", "", "ささやく", "0.9", "", "朝の公園", "2"],
    ["3", "30", "", "あかり", "", "え、なに？", "[小さく笑って]え、なに？", "", "驚いて", "1.1", "", "朝の公園", "3"],
    ["4", "40", "しない", "SE", "", "（鳥の鳴き声）", "", "", "", "", "", "朝の公園", "4"],
]


def write_csv(path: Path, header: list[str], rows: list[list[str]], *, encoding: str = "utf-8-sig", newline: str = "\r\n") -> None:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator=newline)
    writer.writerow(header)
    writer.writerows(rows)
    path.write_bytes(buffer.getvalue().encode(encoding))


def read_csv(path: Path, encoding: str = "utf-8-sig") -> list[list[str]]:
    return list(csv.reader(io.StringIO(path.read_bytes().decode(encoding), newline="")))


def c(client: TestClient) -> Any:
    return client.app.state.container


def lines_by_id(client: TestClient, project_id: str) -> dict[str, dict[str, Any]]:
    with c(client).db.readonly() as conn:
        return {r["source_id_text"]: dict(r) for r in conn.execute("SELECT * FROM lines WHERE project_id = ?", (project_id,))}


def edit_line(client: TestClient, line_id: str, **fields: Any) -> None:
    """What the line editor (stage 4) does: change fields and bump updated_at."""
    sets = ", ".join(f"{k} = ?" for k in fields)
    with c(client).db.transaction() as conn:
        conn.execute(f"UPDATE lines SET {sets}, updated_at = ? WHERE id = ?", (*fields.values(), utc_now_iso() + new_id()[:4], line_id))


def connect(client: TestClient, path: Path, kind: str = "csv", tab: str = "", prefix: str = "") -> str:
    project = client.post("/api/v1/projects", json={"name": "第1話"}).json()
    r = client.put(f"/api/v1/projects/{project['id']}/source", json={"kind": kind, "locator": str(path), "tab_name": tab, "id_prefix": prefix})
    assert r.status_code == 200, r.text
    return project["id"]


def do_import(client: TestClient, project_id: str, choices: dict[str, str] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    preview = client.post(f"/api/v1/projects/{project_id}/import/preview")
    assert preview.status_code == 200, preview.text
    applied = client.post(f"/api/v1/projects/{project_id}/import/apply", json={"preview_id": preview.json()["preview_id"], "choices": choices or {}})
    assert applied.status_code == 200, applied.text
    return preview.json(), applied.json()


def do_writeback(client: TestClient, project_id: str, choices: dict[str, str] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    preview = client.post(f"/api/v1/projects/{project_id}/writeback/preview", json={})
    assert preview.status_code == 200, preview.text
    applied = client.post(f"/api/v1/projects/{project_id}/writeback/apply", json={"preview_id": preview.json()["preview_id"], "choices": choices or {}})
    assert applied.status_code == 200, applied.text
    return preview.json(), applied.json()


@pytest.fixture
def script(tmp_path: Path) -> Path:
    path = tmp_path / "scripts" / "台本.csv"
    path.parent.mkdir()
    write_csv(path, HEADER, ROWS)
    return path


def test_first_import_reads_columns_checks_and_baselines(client: TestClient, script: Path) -> None:
    with c(client).db.transaction() as conn:
        char = repo.create_character(conn, "akari", "あかり", voice_mode="reference")
        repo.add_ref_set(conn, char["id"], "ふだん用", is_default=True)
    project_id = connect(client, script)
    preview, applied = do_import(client, project_id)
    assert preview["columns"]["passthrough"] == ["シーン", "カット"]
    assert [n["id"] for n in preview["new"]] == ["1", "2", "3", "4"] and preview["next_id"] == 5
    codes = {(i["code"], i["id"]) for i in preview["issues"]}
    assert ("tag_japanese", "3") in codes  # decision 24-3
    assert ("speaker_unknown", None) in codes
    unknown = [i for i in preview["issues"] if i["code"] == "speaker_unknown"]
    assert {i["params"]["speaker"] for i in unknown} == {"うき", "SE"}
    assert applied["added"] == 4
    lines = lines_by_id(client, project_id)
    assert lines["2"]["speed"] == 0.9 and lines["2"]["reading"] == "<whisper>ねえ。</whisper>"
    assert lines["4"]["generate"] == 0 and lines["1"]["generate"] == 1
    assert loads_json(lines["1"]["passthrough_json"], []) == [["シーン", "朝の公園"], ["カット", "1"]]
    assert lines["3"]["sheet_row_hint"] == 4 and lines["1"]["origin"] == "source"
    # Nothing changed: a second preview finds nothing.
    again = client.post(f"/api/v1/projects/{project_id}/import/preview").json()
    assert not (again["new"] or again["changes"] or again["conflicts"] or again["gone"] or again["passthrough_only"])


def test_reimport_classifies_every_kind_of_change(client: TestClient, script: Path) -> None:
    project_id = connect(client, script)
    do_import(client, project_id)
    lines = lines_by_id(client, project_id)
    edit_line(client, lines["1"]["id"], reading="[cheerful]おはよう！！")  # app and source differ -> conflict
    edit_line(client, lines["3"]["id"], style_caption="ゆっくり")  # app only -> not in the import
    rows = [r[:] for r in ROWS]
    rows[0][6] = "[happy]おはよう！"
    rows[1][5] = "ねえねえ。"  # source only
    rows[2][12] = "3A"  # pass-through only
    del rows[3]  # gone
    rows.append(["6", "35", "", "うき", "", "実はね。", "", "", "", "", "", "朝の公園", "5"])  # new
    write_csv(script, HEADER, rows)
    preview = client.post(f"/api/v1/projects/{project_id}/import/preview").json()
    assert [n["id"] for n in preview["new"]] == ["6"]
    assert [(ch["id"], [col["key"] for col in ch["columns"]]) for ch in preview["changes"]] == [("2", ["text"])]
    assert [p["id"] for p in preview["passthrough_only"]] == ["3"] and preview["passthrough_only"][0]["columns"] == ["カット"]
    assert [g["id"] for g in preview["gone"]] == ["4"]
    assert [(x["id"], x["key"], x["app"], x["source"]) for x in preview["conflicts"]] == [("1", "reading", "[cheerful]おはよう！！", "[happy]おはよう！")]
    conflict_id = preview["conflicts"][0]["conflict_id"]
    applied = client.post(f"/api/v1/projects/{project_id}/import/apply",
                          json={"preview_id": preview["preview_id"], "choices": {conflict_id: "app"}}).json()
    assert applied == {"added": 1, "changed": 1, "conflicts": 1, "gone": 1, "restored": 0}
    lines = lines_by_id(client, project_id)
    assert lines["2"]["text"] == "ねえねえ。"
    assert lines["1"]["reading"] == "[cheerful]おはよう！！"  # kept the app's value
    assert lines["3"]["style_caption"] == "ゆっくり"  # app-only change survives the import
    assert lines["4"]["in_source"] == 0 and lines["4"]["deleted_at"] is None  # moved aside, not deleted (D-1)
    assert loads_json(lines["3"]["passthrough_json"], [])[1] == ["カット", "3A"]
    # The row comes back: restored.
    rows.append(ROWS[3])
    write_csv(script, HEADER, rows)
    preview = client.post(f"/api/v1/projects/{project_id}/import/preview").json()
    assert [r["id"] for r in preview["restored"]] == ["4"]


def test_writeback_writes_only_app_changes_and_keeps_the_file_format(client: TestClient, script: Path) -> None:
    project_id = connect(client, script)
    do_import(client, project_id)
    lines = lines_by_id(client, project_id)
    edit_line(client, lines["3"]["id"], style_caption="=ゆっくり")  # formula-like text stays text
    edit_line(client, lines["2"]["id"], order_value=35.5, order_text="35.5", generate=0)
    with c(client).db.transaction() as conn:
        repo.create_line(conn, project_id, source_id_text="5", order_value=25, speaker="あかり", text="足したセリフ", origin="app")
        take_id = new_id()
        conn.execute("INSERT INTO takes (id, line_id, take_no, file_rel_path, duration_sec, sample_rate, seed, base_seed, "
                     "candidate_index, fingerprint, fingerprint_parts_json, conditions_json, created_at) "
                     "VALUES (?, ?, 1, 'projects/x/takes/a.wav', 3.456, 48000, 1, 1, 0, 'f', '{}', '{}', ?)",
                     (take_id, lines["1"]["id"], utc_now_iso()))
        conn.execute("UPDATE lines SET adopted_take_id = ?, updated_at = ? WHERE id = ?", (take_id, utc_now_iso(), lines["1"]["id"]))
    preview, applied = do_writeback(client, project_id)
    assert {(w["id"], w["key"], w["value"]) for w in preview["writes"]} == {
        ("3", "style_caption", "=ゆっくり"), ("2", "order", "35.5"), ("2", "generate", "しない")}
    assert preview["new_columns"] == ["採用ファイル", "長さ（秒）"]
    assert {(w["id"], w["key"]) for w in preview["result_writes"]} == {("1", "result_adopted"), ("1", "result_duration")}
    assert [a["id"] for a in preview["appended"]] == ["5"]
    assert applied["backup"].endswith("台本.v001.csv") and Path(applied["backup"]).is_file()
    raw = script.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf") and b"\r\n" in raw  # BOM and CRLF kept
    rows = read_csv(script)
    assert rows[0] == [*HEADER, "採用ファイル", "長さ（秒）"]
    assert rows[2][1] == "35.5" and rows[2][2] == "しない" and rows[3][8] == "=ゆっくり"
    assert rows[1][13].endswith("a.wav") and rows[1][14] == "3.46"
    assert rows[5][:6] == ["5", "25", "", "あかり", "", "足したセリフ"]  # appended at the bottom
    assert rows[4][:6] == ROWS[3][:6]  # untouched row
    # Everything is in step now.
    again = client.post(f"/api/v1/projects/{project_id}/writeback/preview", json={}).json()
    assert again["nothing_to_write"], again
    imported = client.post(f"/api/v1/projects/{project_id}/import/preview").json()
    assert not (imported["new"] or imported["changes"] or imported["conflicts"] or imported["gone"])


def test_writeback_conflict_choices(client: TestClient, script: Path) -> None:
    project_id = connect(client, script)
    do_import(client, project_id)
    lines = lines_by_id(client, project_id)
    edit_line(client, lines["1"]["id"], text="アプリで直した")
    edit_line(client, lines["2"]["id"], text="アプリで直した2")
    rows = [r[:] for r in ROWS]
    rows[0][5] = "台本で直した"
    rows[1][5] = "台本で直した2"
    rows[2][8] = "台本だけで直した"
    write_csv(script, HEADER, rows)
    preview = client.post(f"/api/v1/projects/{project_id}/writeback/preview", json={}).json()
    assert len(preview["conflicts"]) == 2 and preview["source_changed"] == 1 and preview["writes"] == []
    by_id = {x["id"]: x["conflict_id"] for x in preview["conflicts"]}
    client.post(f"/api/v1/projects/{project_id}/writeback/apply",
                json={"preview_id": preview["preview_id"], "choices": {by_id["1"]: "app", by_id["2"]: "source"}})
    rows_now = read_csv(script)
    assert rows_now[1][5] == "アプリで直した" and rows_now[2][5] == "台本で直した2" and rows_now[3][8] == "台本だけで直した"
    lines = lines_by_id(client, project_id)
    assert lines["2"]["text"] == "台本で直した2"  # took the source's value


def test_apply_is_refused_when_either_side_changed_after_the_preview(client: TestClient, script: Path) -> None:
    project_id = connect(client, script)
    do_import(client, project_id)
    lines = lines_by_id(client, project_id)
    edit_line(client, lines["1"]["id"], text="アプリ")
    preview = client.post(f"/api/v1/projects/{project_id}/writeback/preview", json={}).json()
    rows = [r[:] for r in ROWS]
    rows[2][5] = "あとから台本を直した"
    write_csv(script, HEADER, rows)
    r = client.post(f"/api/v1/projects/{project_id}/writeback/apply", json={"preview_id": preview["preview_id"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "source_changed"
    preview = client.post(f"/api/v1/projects/{project_id}/writeback/preview", json={}).json()
    edit_line(client, lines["2"]["id"], text="別の操作")
    r = client.post(f"/api/v1/projects/{project_id}/writeback/apply", json={"preview_id": preview["preview_id"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "app_changed"
    r = client.post(f"/api/v1/projects/{project_id}/writeback/apply", json={"preview_id": "nope"})
    assert r.json()["error"]["code"] == "preview_expired"


def sync_state(client: TestClient, project_id: str) -> tuple[Any, ...]:
    with c(client).db.readonly() as conn:
        baselines = conn.execute(
            "SELECT b.* FROM line_baseline b JOIN lines l ON l.id = b.line_id WHERE l.project_id = ? "
            "ORDER BY b.line_id, b.column_key", (project_id,),
        )
        return (
            lines_by_id(client, project_id),
            [tuple(row) for row in baselines],
            c(client).sync.source(project_id),
        )


@pytest.mark.parametrize("change", ["file", "disconnect", "prefix", "export", "switch_back"])
@pytest.mark.parametrize("operation", ["import", "writeback"])
def test_preview_belongs_to_the_original_connection(
    client: TestClient, script: Path, tmp_path: Path, change: str, operation: str,
) -> None:
    project_id = connect(client, script)
    do_import(client, project_id)
    project_url = f"/api/v1/projects/{project_id}"
    edit_line(client, lines_by_id(client, project_id)["1"]["id"], text="App edit")
    rows = [r[:] for r in ROWS]
    rows[1][5] = "Source edit"
    write_csv(script, HEADER, rows)
    other = tmp_path / "other.csv"
    other.write_bytes(script.read_bytes())
    preview = client.post(f"{project_url}/{operation}/preview").json()
    original_source = c(client).sync.source(project_id)
    if change == "disconnect":
        changed = client.delete(f"{project_url}/source")
    elif change == "export":
        changed = client.post(f"{project_url}/script/export", json={
            "format": "csv", "path": str(other), "overwrite": True, "connect_as_source": True,
        })
    else:
        changed = client.put(f"{project_url}/source", json={
            "kind": "csv", "locator": str(script if change == "prefix" else other),
            "id_prefix": "chapter-" if change == "prefix" else "",
        })
        assert changed.json()["id"] == original_source["id"]
        if change == "switch_back":
            changed = client.put(f"{project_url}/source", json={"kind": "csv", "locator": str(script)})
    assert changed.status_code == 200, changed.text
    before = sync_state(client, project_id), script.read_bytes(), other.read_bytes()

    rejected = client.post(f"{project_url}/{operation}/apply", json={"preview_id": preview["preview_id"]})

    assert (sync_state(client, project_id), script.read_bytes(), other.read_bytes()) == before
    assert rejected.status_code == 409 and rejected.json()["error"]["code"] == "source_changed"


@pytest.mark.parametrize("operation", ["import", "writeback", "new_project"])
def test_preview_expires_without_another_preview(
    client: TestClient, script: Path, monkeypatch: pytest.MonkeyPatch, operation: str,
) -> None:
    project_id = connect(client, script)
    project_url = f"/api/v1/projects/{project_id}"
    clock = SimpleNamespace(monotonic=lambda: 100)
    monkeypatch.setattr(sync_service, "time", clock)
    if operation == "new_project":
        preview = client.post("/api/v1/sources/import/preview", json={"kind": "csv", "locator": str(script)})
        apply_url = "/api/v1/projects/from-source"
        extra = {"name": "Expired"}
    else:
        preview = client.post(f"{project_url}/{operation}/preview")
        apply_url = f"{project_url}/{operation}/apply"
        extra = {}
    assert preview.status_code == 200, preview.text
    clock.monotonic = lambda: 3701
    before = sync_state(client, project_id), script.read_bytes()
    response = client.post(apply_url, json={"preview_id": preview.json()["preview_id"], **extra})
    assert response.status_code == 409 and response.json()["error"]["code"] == "preview_expired"
    assert (sync_state(client, project_id), script.read_bytes()) == before
    assert len(client.get("/api/v1/projects").json()) == 1


def test_writeback_rechecks_capability(client: TestClient, script: Path) -> None:
    project_id = connect(client, script)
    do_import(client, project_id)
    edit_line(client, lines_by_id(client, project_id)["1"]["id"], text="App edit")
    url = f"/api/v1/projects/{project_id}/writeback"
    preview = client.post(f"{url}/preview").json()
    assert client.patch("/api/v1/settings", json={"writeback_enabled": False}).status_code == 200
    before = sync_state(client, project_id), script.read_bytes()
    response = client.post(f"{url}/apply", json={"preview_id": preview["preview_id"]})
    assert (sync_state(client, project_id), script.read_bytes()) == before
    assert response.status_code == 400
    assert response.json()["error"] == {"code": "writeback_unavailable", "params": {"reason": "writeback_disabled"}}


def test_import_uses_reviewed_source_values_and_consumes_only_its_own_confirmation(
    client: TestClient, script: Path,
) -> None:
    project_id = connect(client, script)
    other = connect(client, script)
    url = f"/api/v1/projects/{project_id}"
    preview = client.post(f"{url}/import/preview").json()
    request = {"preview_id": preview["preview_id"]}
    for wrong_url in (f"{url}/writeback/apply", f"/api/v1/projects/{other}/import/apply"):
        rejected = client.post(wrong_url, json=request)
        assert rejected.status_code == 409 and rejected.json()["error"]["code"] == "preview_expired"
    rows = [r[:] for r in ROWS]
    rows[0][5] = "Source edit made after review"
    write_csv(script, HEADER, rows)
    applied = client.post(f"{url}/import/apply", json=request)
    assert applied.status_code == 200 and applied.json()["added"] == 4
    assert lines_by_id(client, project_id)["1"]["text"] == ROWS[0][5]
    before = sync_state(client, project_id)
    repeated = client.post(f"{url}/import/apply", json=request)
    assert repeated.status_code == 409 and repeated.json()["error"]["code"] == "preview_expired"
    assert sync_state(client, project_id) == before
    preview, _ = do_import(client, project_id)
    assert len(preview["changes"]) == 1
    assert lines_by_id(client, project_id)["1"]["text"] == rows[0][5]


@pytest.mark.parametrize("change", ["edit", "switch", "disable", "duplicate"])
def test_writeback_rechecks_after_source_reread(
    client: TestClient, script: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str,
) -> None:
    project_id = connect(client, script)
    do_import(client, project_id)
    line_id = lines_by_id(client, project_id)["1"]["id"]
    edit_line(client, line_id, text="App edit")
    edit_line(client, lines_by_id(client, project_id)["2"]["id"], text="Write this")
    rows = [r[:] for r in ROWS]
    rows[0][5] = "Source edit"
    write_csv(script, HEADER, rows)
    other = tmp_path / "other.csv"
    other.write_bytes(script.read_bytes())
    project_url = f"/api/v1/projects/{project_id}"
    preview = client.post(f"{project_url}/writeback/preview").json()
    request = {"preview_id": preview["preview_id"], "choices": {preview["conflicts"][0]["conflict_id"]: "source"}}
    before = script.read_bytes()
    read = c(client).sync._read
    triggered = False

    def during_read(source: dict[str, Any]) -> Any:
        nonlocal triggered
        if not triggered:
            triggered = True
            if change == "edit":
                response = client.patch(f"/api/v1/lines/{line_id}", json={"text": "Saved during reread"})
            elif change == "switch":
                response = client.put(f"{project_url}/source", json={"kind": "csv", "locator": str(other)})
            elif change == "disable":
                response = client.patch("/api/v1/settings", json={"writeback_enabled": False})
            else:
                response = client.post(f"{project_url}/writeback/apply", json=request)
                assert response.status_code == 409 and response.json()["error"]["code"] == "preview_expired"
                return read(source)
            assert response.status_code == 200, response.text
        return read(source)

    monkeypatch.setattr(c(client).sync, "_read", during_read)
    applied = client.post(f"{project_url}/writeback/apply", json=request)
    if change == "duplicate":
        assert applied.status_code == 200
        assert read_csv(script)[2][5] == "Write this"
        return
    expected = {"edit": "app_changed", "switch": "source_changed", "disable": "writeback_unavailable"}
    assert script.read_bytes() == before == other.read_bytes()
    assert applied.json()["error"]["code"] == expected[change]
    assert lines_by_id(client, project_id)["1"]["text"] == ("Saved during reread" if change == "edit" else "App edit")


@pytest.mark.parametrize("prefix", ["", "chapter-"])
def test_writeback_db_failure_reports_external_success_and_does_not_append_twice(
    client: TestClient, script: Path, monkeypatch: pytest.MonkeyPatch, prefix: str,
) -> None:
    project_id = connect(client, script, prefix=prefix)
    do_import(client, project_id)
    with c(client).db.transaction() as conn:
        repo.create_line(conn, project_id, source_id_text="5", order_value=50, speaker="A", text="Added", origin="app")
    url = f"/api/v1/projects/{project_id}"
    preview = client.post(f"{url}/writeback/preview").json()
    request = {"preview_id": preview["preview_id"]}
    before = sync_state(client, project_id)

    def fail_baseline(*_args: Any) -> None:
        raise sqlite3.OperationalError("simulated database error")

    with monkeypatch.context() as patch:
        patch.setattr(c(client).sync, "_baseline", fail_baseline)
        failed = client.post(f"{url}/writeback/apply", json=request)
    assert failed.status_code == 409 and failed.json()["error"]["code"] == "writeback_partial"
    assert sync_state(client, project_id) == before
    assert [row[0] for row in read_csv(script)[1:]].count("5") == 1
    repeated = client.post(f"{url}/writeback/apply", json=request)
    assert repeated.json()["error"]["code"] == "preview_expired"
    fresh = client.post(f"{url}/writeback/preview").json()
    assert fresh["appended"] == []
    imported, _ = do_import(client, project_id)
    assert imported["new"] == []
    assert len(lines_by_id(client, project_id)) == 5


def test_ids_numbers_prefix_and_duplicates(client: TestClient, tmp_path: Path) -> None:
    path = tmp_path / "ids.csv"
    write_csv(path, HEADER[:6], [["0001", "10", "", "あ", "", "a"], ["1", "20", "", "あ", "", "b"], ["", "30", "", "あ", "", "c"],
                                 ["7", "40", "", "あ", "", "d"]], encoding="cp932", newline="\n")
    project_id = connect(client, path, prefix="ep2-")
    preview, _ = do_import(client, project_id)
    codes = [(i["code"], i["row"]) for i in preview["issues"]]
    assert ("id_duplicate", 3) in codes and ("id_empty", 4) in codes  # "1" equals "0001" (decision 4-8)
    assert preview["next_id"] == 8
    lines = lines_by_id(client, project_id)
    assert set(lines) == {"0001", "7"} and lines["0001"]["match_key"] == "ep2-1"  # the ID text is kept (4-7)
    edit_line(client, lines["7"]["id"], text="dd")
    do_writeback(client, project_id)
    raw = path.read_bytes()
    assert b"\r\n" not in raw and raw.decode("cp932").splitlines()[4] == "7,40,,あ,,dd"  # Shift_JIS and LF kept


def test_missing_required_columns(client: TestClient, tmp_path: Path) -> None:
    path = tmp_path / "bad.csv"
    write_csv(path, ["ID", "Speaker", "せりふ"], [["1", "a", "b"]])
    project_id = connect(client, path)
    r = client.post(f"/api/v1/projects/{project_id}/import/preview")
    assert r.status_code == 400 and r.json()["error"]["code"] == "columns_invalid"
    assert set(r.json()["error"]["params"]["missing"]) == {"Order", "Line"}  # English names: the sheet uses them


def test_english_header_is_accepted(client: TestClient, tmp_path: Path) -> None:
    path = tmp_path / "en.csv"
    write_csv(path, ["ID", "Order", "Speaker", "Line", "Delivery"], [["1", "10", "Akari", "Hi.", "cheerful"]])
    project_id = connect(client, path)
    do_import(client, project_id)
    assert lines_by_id(client, project_id)["1"]["style_caption"] == "cheerful"


def test_writeback_can_be_turned_off(client: TestClient, script: Path) -> None:
    project_id = connect(client, script)
    client.patch("/api/v1/settings", json={"writeback_enabled": False})
    r = client.post(f"/api/v1/projects/{project_id}/writeback/preview", json={})
    assert r.status_code == 400 and r.json()["error"]["params"]["reason"] == "writeback_disabled"
    assert client.get(f"/api/v1/projects/{project_id}").json()["source"]["can_write"] is False


def test_a_line_added_in_the_app_does_not_show_as_a_pass_through_change_after_write_back(client: TestClient, script: Path) -> None:
    project_id = connect(client, script)
    do_import(client, project_id)
    with c(client).db.transaction() as conn:
        repo.create_line(conn, project_id, source_id_text="5", order_value=25, speaker="あかり", text="足した", origin="app")
    do_writeback(client, project_id)
    again = client.post(f"/api/v1/projects/{project_id}/import/preview").json()
    assert again["passthrough_only"] == [] and again["changes"] == []


def test_new_project_from_source_preview_leaves_no_project_until_applied(client: TestClient, script: Path) -> None:
    # P-1: previewing a source before creating a project does not create any project on cancel.
    r = client.post("/api/v1/sources/import/preview", json={"kind": "csv", "locator": str(script), "tab_name": "", "id_prefix": ""})
    assert r.status_code == 200, r.text
    preview = r.json()
    assert [n["id"] for n in preview["new"]] == ["1", "2", "3", "4"]
    assert client.get("/api/v1/projects").json() == []

    # Applying creates the project, connects the source, and imports the lines in one step.
    created = client.post("/api/v1/projects/from-source", json={"name": "第1話", "preview_id": preview["preview_id"]})
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["added"] == 4
    project = body["project"]
    assert project["name"] == "第1話" and Path(project["folder_path"]).name == project["folder_name"]
    projects = client.get("/api/v1/projects").json()
    assert len(projects) == 1 and projects[0]["id"] == project["id"]
    lines = lines_by_id(client, project["id"])
    assert set(lines) == {"1", "2", "3", "4"}
    assert loads_json(lines["1"]["passthrough_json"], []) == [["シーン", "朝の公園"], ["カット", "1"]]


def test_writeback_permission_error_returns_source_locked(
    client: TestClient, script: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # P-4: locked CSV file returns 409 source_locked instead of 500 internal_error.
    project_id = connect(client, script)
    do_import(client, project_id)
    lines = lines_by_id(client, project_id)
    edit_line(client, lines["1"]["id"], text="アプリで変更")
    preview = client.post(f"/api/v1/projects/{project_id}/writeback/preview", json={}).json()

    from app.sources import csv_source

    def locked_replace(src: Any, dst: Any) -> None:
        raise PermissionError(13, "Permission denied", str(dst))

    monkeypatch.setattr(csv_source.os, "replace", locked_replace)
    r = client.post(f"/api/v1/projects/{project_id}/writeback/apply", json={"preview_id": preview["preview_id"]})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "source_locked"
    assert not script.with_name(script.name + ".gochamazevox-tmp").exists()


def test_task_export_permission_error_returns_file_locked(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # P-4: other file writes (such as task package export) return 409 file_locked on PermissionError.
    with c(client).db.transaction() as conn:
        project = repo.create_project(conn, "書き出し試験")
        line = repo.create_line(conn, project["id"], source_id_text="1", order_value=10, speaker="店員", voice_caption="若い声", text="テスト", origin="app")

    from app.services import task_exchange

    def locked_replace(self: Path, target: Path) -> Path:
        raise PermissionError(13, "Permission denied", str(target))

    monkeypatch.setattr(Path, "replace", locked_replace)
    r = client.post(
        "/api/v1/generation/tasks/export",
        json={"project_id": project["id"], "line_ids": [line["id"]], "count": 1},
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "file_locked"
    assert not list((c(client).paths.data_dir / "exchange").glob("*.part"))
    assert task_exchange  # imported for clarity


def test_ref_set_header_aliases_import_and_writeback_keeps_existing_header(client: TestClient, tmp_path: Path) -> None:
    """E-6: both '参照の組'/'参照音声グループ' and 'Reference set'/'Reference audio group' are read;
    write-back preserves the existing header name without rewriting it."""
    # 1. New Japanese header '参照音声グループ'
    ja_new = tmp_path / "ja_new.csv"
    write_csv(ja_new, ["ID", "並び順", "話者", "セリフ", "参照音声グループ"], [["1", "10", "あかり", "おはよう", "ふだん用"]])
    p1 = connect(client, ja_new)
    do_import(client, p1)
    assert lines_by_id(client, p1)["1"]["ref_set_name"] == "ふだん用"

    # 2. Old Japanese header '参照の組': read works, and write-back keeps '参照の組' untouched.
    ja_old = tmp_path / "ja_old.csv"
    write_csv(ja_old, ["ID", "並び順", "話者", "セリフ", "参照の組"], [["1", "10", "あかり", "おはよう", "ふだん用"]])
    p2 = connect(client, ja_old)
    do_import(client, p2)
    lines = lines_by_id(client, p2)
    assert lines["1"]["ref_set_name"] == "ふだん用"
    edit_line(client, lines["1"]["id"], ref_set_name="明るい演技用")
    do_writeback(client, p2)
    written = read_csv(ja_old)
    assert written[0][4] == "参照の組"  # existing header is NOT rewritten
    assert written[1][4] == "明るい演技用"

    # 3. English headers: both 'Reference set' and 'Reference audio group' are accepted.
    en_old = tmp_path / "en_old.csv"
    write_csv(en_old, ["ID", "Order", "Speaker", "Line", "Reference set"], [["1", "10", "Akari", "Hi", "normal"]])
    p3 = connect(client, en_old)
    do_import(client, p3)
    assert lines_by_id(client, p3)["1"]["ref_set_name"] == "normal"

    en_new = tmp_path / "en_new.csv"
    write_csv(en_new, ["ID", "Order", "Speaker", "Line", "Reference audio group"], [["1", "10", "Akari", "Hi", "bright"]])
    p4 = connect(client, en_new)
    do_import(client, p4)
    assert lines_by_id(client, p4)["1"]["ref_set_name"] == "bright"

    # 4. Both aliases in the same header count as duplicate columns.
    dup = tmp_path / "dup.csv"
    write_csv(dup, ["ID", "並び順", "話者", "セリフ", "参照の組", "参照音声グループ"], [["1", "10", "あかり", "hi", "a", "b"]])
    p5 = connect(client, dup)
    r = client.post(f"/api/v1/projects/{p5}/import/preview")
    assert r.status_code == 400 and r.json()["error"]["code"] == "columns_invalid"
    assert "参照音声グループ" in r.json()["error"]["params"]["duplicates"]
