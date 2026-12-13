"""Production-only use of the real application API with synthetic test media."""
import io
import json
import runpy
import time
from pathlib import Path

import pytest
from test_automation import call
from test_generation import container, make_client, setup_project, takes_of, wait_idle  # noqa: F401
from test_mcp import AppThroughTestClient, rpc, tool

from app.mcp.production import Production, confirm
from app.mcp.server import READ_ONLY_TOOLS, Server, Tools
from app.services import repo


class Local(AppThroughTestClient):
    port = 18080

    def call(self, method, path, body=None):
        response = super().call(method, path, body)
        if path == "/app/info":
            response.update(port=self.port, data_dir_verified=True)
        return response


def start(c, ask=lambda _: True):
    s = Server(Production(Tools(Local(c)), READ_ONLY_TOOLS, ask))
    rpc(s, "initialize", {"capabilities": {"elicitation": {}}})
    assert call(s, "get_app_info")["production"]
    return s


def apply(s, p):
    return call(s, "apply_production", review_id=p["review_id"])


def refused(s, p):
    assert tool(s, "apply_production", review_id=p["review_id"])[1]


@pytest.mark.parametrize("result,allowed", [
    ({"action": "accept", "content": {"approve": True}}, True),
    ({"action": "accept", "content": {"approve": "true"}}, False),
    ({"action": "accept", "content": {"approve": False}}, False),
    ({"action": "accept"}, False), ({"action": "decline"}, False), ({"action": "cancel"}, False),
])
def test_confirmation(monkeypatch, result, allowed):
    monkeypatch.setattr("app.mcp.production.secrets.token_hex", lambda n: "x")
    for key in ["x", "other"]:
        reply = json.dumps({"jsonrpc": "2.0", "id": key, "result": result})
        assert confirm(io.StringIO(reply), io.StringIO(), "test") is (allowed and key == "x")


def test_refusal_and_restart(make_client):  # noqa: F811
    c = make_client()
    pid, ids = setup_project(c, [{}])
    s = start(c, lambda _: False)
    names = {x["name"] for x in rpc(s, "tools/list")["result"]["tools"]}
    for name in ["adopt_take", "rate_take", "reject_take", "update_lines", "generate", "export_audio", "set_source"]:
        assert name not in names and tool(s, name)[1]
    args = dict(project_id=pid, line_id=ids[0], reading="あ")
    assert tool(s, "prepare_reading", **args, text="b")[1]
    for state in ["decline", "missing", "expired", "restart"]:
        p = call(s, "prepare_reading", **args)
        if state == "expired":
            k = p["review_id"]
            s.tools.pending[k] = (time.monotonic()-901, *s.tools.pending[k][1:])
        if state == "restart":
            container(c).production_instance = "e"*32
        s.tools.enabled = state != "missing"
        s.tools.ask = lambda _, choice=state: choice != "decline"
        refused(s, p)
        refused(s, p)
    assert not c.get(f"/api/v1/projects/{pid}/lines").json()["lines"][0]["reading"]


def test_csv(make_client):  # noqa: F811
    c = make_client()
    s = start(c)
    folder = container(c).paths.data_dir / "production-inbox"
    folder.mkdir()
    path = folder / "test.csv"
    path.write_text("ID,並び順,話者,セリフ,読み上げ,生成\n1,10,あ,はい,ハイ,しない\n", encoding="utf-8-sig")
    args = dict(filename=path.name, name="test")
    assert tool(s, "prepare_csv", filename="../test.csv", **{"name": "test"})[1]
    p = call(s, "prepare_csv", **args)
    assert p["new"][0]["reading"] == "ハイ" and p["new"][0]["generate"] is False
    for row in ["1,10,あ,はい,0", "1,10,あ,はい,\n1,11,あ,いいえ,"]:
        path.write_text("ID,並び順,話者,セリフ,生成\n" + row + "\n", encoding="utf-8-sig")
        refused(s, call(s, "prepare_csv", **args))
    path.write_text("ID,並び順,話者,セリフ\n1,10,あ,いいえ\n", encoding="utf-8-sig")
    refused(s, p)
    assert not call(s, "list_projects")
    p = call(s, "prepare_csv", **args)
    assert call(s, "get_app_info")["client_confirmation"]
    assert apply(s, p)["added"] == 1
    refused(s, p)
    assert len(call(s, "list_projects")) == 1


def test_produce(make_client):  # noqa: F811
    c = make_client()
    pid, ids = setup_project(c, [{}, {"generate": False}])
    s = start(c)
    args = dict(project_id=pid, line_ids=ids, count=2, mode="total", request_id="job1")
    p = call(s, "prepare_generation", **args)
    assert p["total"] == 2
    read = call(s, "prepare_reading", project_id=pid, line_id=ids[0], reading="せりふ")
    assert apply(s, read)["updated"] == ids[:1]
    refused(s, p)
    assert not call(s, "list_jobs")
    p = call(s, "prepare_generation", **args)
    job = apply(s, p)
    refused(s, p)
    wait_idle(c)
    assert call(s, "get_request", request_id="job1")["job_ids"] == job["job_ids"]
    assert not takes_of(c, ids[1])
    takes = takes_of(c, ids[0])
    assert len(takes) == 2
    def choose(n):
        assert c.post(f"/api/v1/lines/{ids[0]}/adopt", json={"take_id": takes[n]["id"]}).is_success
    choose(0)
    p = call(s, "prepare_export", project_id=pid)
    choose(1)
    refused(s, p)
    assert not list(container(c).paths.exports_dir.rglob("*.wav"))
    saved = json.dumps({"combined_srt": True, "per_line_srt": True, "gap_sec": 1.5})
    with container(c).db.transaction() as conn:
        conn.execute("UPDATE projects SET export_prefs_json=? WHERE id=?", (saved, pid))
    p = call(s, "prepare_export", project_id=pid)
    lines = call(s, "list_lines", project_id=pid)
    receipt = apply(s, p)
    assert receipt["audio_count"] == 1
    assert not list(container(c).paths.exports_dir.rglob("*.srt"))
    with container(c).db.readonly() as conn:
        assert conn.execute("SELECT export_prefs_json FROM projects WHERE id=?", (pid,)).fetchone()[0] == saved
    verifier = Path(__file__).parents[2] / "skills/gochamazevox-v09/scripts/verify_export.py"
    if verifier.is_file():
        report = runpy.run_path(str(verifier))["verify"](receipt, lines=lines)
        assert report["verified"] and report["snapshot_checked"]
    refused(s, p)
    assert len(list(container(c).paths.exports_dir.rglob("*.wav"))) == 1


def test_generation_confirmation_uses_reviewed_labels(make_client):  # noqa: F811
    c = make_client()
    pid, ids = setup_project(c, [{} for _ in range(9)])
    with container(c).db.transaction() as conn:
        conn.execute("UPDATE projects SET name=? WHERE id=?", ("会話\n\u202e甲", pid))
        other = repo.create_project(conn, "会話（控え）")["id"]
        conn.execute("UPDATE lines SET source_id_text=? WHERE id=?", ("場面A-03", ids[0]))
    messages = []

    def approve_then_rename(message):
        messages.append(message)
        with container(c).db.transaction() as conn:
            conn.execute("UPDATE lines SET source_id_text=? WHERE id=?", ("移動後", ids[0]))
        return True

    s = start(c, approve_then_rename)
    args = dict(project_id=pid, line_ids=ids, count=2, mode="total", request_id="review-labels")
    quote = call(s, "prepare_generation", **args)
    assert len(quote["lines"]) == 9 and quote["lines"][0]["source_id"] == "場面A-03"
    refused(s, quote)
    assert len(messages) == 1
    assert f"プロジェクト　会話 甲（ID {pid}）" in messages[0]
    assert "指定 9セリフ／今回追加 18本／合計を各2本にそろえる" in messages[0]
    assert "台本ID 場面A-03" in messages[0] and "ほか 1セリフ" in messages[0]
    assert "\u202e" not in messages[0] and other not in messages[0] and "会話（控え）" not in messages[0]
    assert not call(s, "list_jobs")

    quote = call(s, "prepare_generation", **args)
    with container(c).db.transaction() as conn:
        conn.execute("UPDATE projects SET name=? WHERE id=?", ("変更した名前", pid))
    s.tools.ask = lambda _: True
    refused(s, quote)
    assert not call(s, "list_jobs")


def test_export_confirmation_identifies_adopted_audio(make_client):  # noqa: F811
    c = make_client()
    pid, ids = setup_project(c, [{}])
    messages = []
    s = start(c, lambda message: messages.append(message) or True)
    apply(s, call(s, "prepare_generation", project_id=pid, line_ids=ids, count=1, mode="add",
                  request_id="generate-one"))
    wait_idle(c)
    take = takes_of(c, ids[0])[0]
    assert c.post(f"/api/v1/lines/{ids[0]}/adopt", json={"take_id": take["id"]}).is_success
    quote = call(s, "prepare_export", project_id=pid)
    changes = quote["changes"]
    source_id = changes["adopted"][0]["id"]
    s.tools.ask = lambda message: messages.append(message) or False
    refused(s, quote)
    message = messages[-1]
    assert f"プロジェクト　{changes['project']}（ID {pid}）" in message
    assert f"台本ID {source_id}／テイク 1" in message
    assert "行別WAV 1本、管理ファイル2件" in message
    assert "保存先　このアプリの既定の書き出しフォルダー" in message
    assert changes["parent"] not in message
    assert not list(container(c).paths.exports_dir.iterdir())


def test_generation_confirmation_with_old_application(make_client, monkeypatch):  # noqa: F811
    c = make_client()
    pid, ids = setup_project(c, [{}])
    messages = []
    s = start(c, lambda message: messages.append(message) or False)
    original_call = s.tools.client.call

    def old_call(method, path, body=None):
        response = original_call(method, path, body)
        if path.endswith("/generation") and "preview_token" in response:
            response.pop("project")
            for row in response["lines"]:
                row.pop("source_id")
        return response

    monkeypatch.setattr(s.tools.client, "call", old_call)
    quote = call(s, "prepare_generation", project_id=pid, line_ids=ids, count=1, mode="add",
                 request_id="existing-application")
    refused(s, quote)
    assert "このサーバーの見積もりではプロジェクト名と台本IDを表示できません" in messages[0]
    assert pid in messages[0] and ids[0] in messages[0]
    assert not call(s, "list_jobs")


def test_wrong_instance_and_output_folder(make_client, tmp_path):  # noqa: F811
    c = make_client()
    pid, ids = setup_project(c, [{}])
    s = start(c)
    args = dict(project_id=pid, line_ids=ids, count=1, mode="total", request_id="demo")
    p = call(s, "prepare_generation", **args)
    # Replace the server between the last connection check and the POST.
    path, body = s.tools.pending[p["review_id"]][1:3]
    container(c).production_instance = "0" * 32
    assert c.post("/api/v1" + path, json=body).status_code == 409
    call(s, "get_app_info")
    refused(s, p)
    assert not call(s, "list_jobs")
    apply(s, call(s, "prepare_generation", **args))
    wait_idle(c)
    take = takes_of(c, ids[0])[0]
    assert c.post(f"/api/v1/lines/{ids[0]}/adopt", json={"take_id": take["id"]}).is_success
    p = call(s, "prepare_export", project_id=pid)
    external = tmp_path / "custom"
    external.mkdir()
    with container(c).db.transaction() as conn:
        conn.execute("UPDATE projects SET export_prefs_json=? WHERE id=?",
                     (json.dumps({"folder": str(external)}), pid))
    refused(s, p)
    assert not list(external.iterdir())
    assert not list(container(c).paths.exports_dir.rglob("*.wav"))
