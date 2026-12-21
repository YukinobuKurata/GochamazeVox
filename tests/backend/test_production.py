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

from app.engine.engine import PDD4_COMMIT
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
    verifier = Path(__file__).parents[2] / "skills/gochamazevox-operation-guide/scripts/verify_export.py"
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


def test_selected_export_confirmation_and_boundaries(make_client, tmp_path, monkeypatch):  # noqa: F811
    c = make_client()
    pid, ids = setup_project(c, [*[{} for _ in range(10)], {"generate": False}])
    other_pid, other_ids = setup_project(c, [{}], with_character=False)
    assert other_pid != pid
    s = start(c)
    apply(s, call(s, "prepare_generation", project_id=pid, line_ids=ids[:9], count=2, mode="total",
                  request_id="sel-gen"))
    wait_idle(c)
    for lid in ids[:9]:
        tks = takes_of(c, lid)
        assert c.post(f"/api/v1/lines/{lid}/adopt", json={"take_id": tks[0]["id"]}).is_success
    saved = json.dumps({"audio_format": "mp3", "combined_srt": True, "combined_wav": True, "per_line_srt": True})
    with container(c).db.transaction() as conn:
        conn.execute("UPDATE projects SET export_prefs_json=? WHERE id=?", (saved, pid))

    # 1. Reversed line_ids + unadopted + disabled -> script order, exact counts, decline writes nothing.
    messages = []
    s.tools.ask = lambda message: messages.append(message) or False
    requested = [ids[4], ids[1], ids[9], ids[10]]
    quote = call(s, "prepare_export", project_id=pid, line_ids=requested)
    changes = quote["changes"]
    assert changes["scope"] == "selected"
    assert changes["requested_count"] == 4
    assert changes["skipped_count"] == 2
    assert changes["audio_count"] == 2
    assert [row["line_id"] for row in changes["adopted"]] == [ids[1], ids[4]]
    refused(s, quote)
    msg = messages[-1]
    assert "指定 4セリフのうち採用済み音声 2セリフ（出力対象外 2セリフ）" in msg
    assert "出力　行別WAV 2本、管理ファイル2件" in msg
    first_label = f"台本ID {changes['adopted'][0]['id']}／テイク 1"
    second_label = f"台本ID {changes['adopted'][1]['id']}／テイク 1"
    assert msg.index(first_label) < msg.index(second_label)
    assert not list(container(c).paths.exports_dir.rglob("*.wav"))

    # 2. Approve selected export -> only 2 WAVs, verify_export passes with full lines snapshot, GUI prefs preserved.
    s.tools.ask = lambda message: messages.append(message) or True
    quote = call(s, "prepare_export", project_id=pid, line_ids=requested)
    all_lines = call(s, "list_lines", project_id=pid)
    receipt = apply(s, quote)
    assert receipt["audio_count"] == 2
    assert [item["line_id"] for item in receipt["verification"]["items"]] == [ids[1], ids[4]]
    verifier = Path(__file__).parents[2] / "skills/gochamazevox-operation-guide/scripts/verify_export.py"
    if verifier.is_file():
        report = runpy.run_path(str(verifier))["verify"](receipt, lines=all_lines)
        assert report["verified"] and report["snapshot_checked"] and report["adopted"] == 2
    with container(c).db.readonly() as conn:
        assert conn.execute("SELECT export_prefs_json FROM projects WHERE id=?", (pid,)).fetchone()[0] == saved

    # 3. Over 8 adopted selected lines -> shows "ほか 1セリフ" without skipped label.
    s.tools.ask = lambda message: messages.append(message) or False
    quote9 = call(s, "prepare_export", project_id=pid, line_ids=ids[:9])
    assert quote9["changes"]["requested_count"] == 9 and quote9["changes"]["skipped_count"] == 0
    refused(s, quote9)
    assert "指定 9セリフのうち採用済み音声 9セリフ\n" in messages[-1]
    assert "出力対象外" not in messages[-1]
    assert "ほか 1セリフ" in messages[-1]

    # 4. Invalid selections and no-audio selections must be rejected (never silently widened to all).
    for bad in ([], [""], ["   "], [ids[0], ids[0]], ["missing-id"], [other_ids[0]], [ids[9], ids[10]]):
        err, failed = tool(s, "prepare_export", project_id=pid, line_ids=bad)
        assert failed, (bad, err)
    assert c.post(f"/api/v1/production/{container(c).production_instance}/export",
                  json={"project_id": pid, "line_ids": []}).status_code == 422

    # 5. Token cross-use (all vs selected) and post-preview state changes -> 409 preview_changed.
    s.tools.ask = lambda _: True
    pid2, ids2 = setup_project(c, [{}, {}], with_character=False)
    apply(s, call(s, "prepare_generation", project_id=pid2, line_ids=ids2[:1], count=1, mode="add",
                  request_id="sel-gen-2"))
    wait_idle(c)
    tk2 = takes_of(c, ids2[0])[0]
    assert c.post(f"/api/v1/lines/{ids2[0]}/adopt", json={"take_id": tk2["id"]}).is_success
    prod_ep = f"/api/v1/production/{container(c).production_instance}/export"
    all_tok = c.post(prod_ep, json={"project_id": pid2}).json()["preview_token"]
    sel_tok = c.post(prod_ep, json={"project_id": pid2, "line_ids": [ids2[0]]}).json()["preview_token"]
    assert c.post(prod_ep, json={"project_id": pid2, "line_ids": [ids2[0]], "preview_token": all_tok}).status_code == 409
    assert c.post(prod_ep, json={"project_id": pid2, "preview_token": sel_tok}).status_code == 409
    assert c.post(prod_ep, json={"project_id": pid2, "line_ids": ids2, "preview_token": sel_tok}).status_code == 409

    # Post-preview changes: adoption switch, source_id rename, project rename, disabled line re-enabled.
    s.tools.ask = lambda _: True
    q_adopt = call(s, "prepare_export", project_id=pid, line_ids=[ids[0]])
    assert c.post(f"/api/v1/lines/{ids[0]}/adopt", json={"take_id": takes_of(c, ids[0])[1]["id"]}).is_success
    refused(s, q_adopt)

    q_src = call(s, "prepare_export", project_id=pid, line_ids=[ids[0]])
    with container(c).db.transaction() as conn:
        conn.execute("UPDATE lines SET source_id_text=? WHERE id=?", ("改名後ID", ids[0]))
    refused(s, q_src)

    q_proj = call(s, "prepare_export", project_id=pid, line_ids=[ids[0]])
    with container(c).db.transaction() as conn:
        conn.execute("UPDATE projects SET name=? WHERE id=?", ("改名後作品", pid))
    refused(s, q_proj)

    q_gen = call(s, "prepare_export", project_id=pid, line_ids=[ids[0], ids[10]])
    with container(c).db.transaction() as conn:
        conn.execute("UPDATE lines SET generate=1 WHERE id=?", (ids[10],))
    refused(s, q_gen)

    # 6. Custom destination folder blocks selected export too.
    external = tmp_path / "custom-selected"
    external.mkdir()
    with container(c).db.transaction() as conn:
        conn.execute("UPDATE projects SET export_prefs_json=? WHERE id=?",
                     (json.dumps({"folder": str(external)}), pid))
    err, failed = tool(s, "prepare_export", project_id=pid, line_ids=[ids[0]])
    assert failed and err["error"]["error"]["code"] == "export_path_invalid"
    with container(c).db.transaction() as conn:
        conn.execute("UPDATE projects SET export_prefs_json=? WHERE id=?", ("{}", pid))

    # 7. Old application server without "production_export_selected" rejects line_ids without POSTing,
    #    while full export (line_ids omitted) remains backward-compatible.
    orig_call = s.tools.client.call
    seen_export_posts = []

    def legacy_call(method, path, body=None):
        if path.endswith("/export"):
            seen_export_posts.append(body)
        res = orig_call(method, path, body)
        if path == "/app/info":
            res = {**res, "automation": [a for a in res["automation"] if a != "production_export_selected"]}
        return res

    monkeypatch.setattr(s.tools.client, "call", legacy_call)
    err, failed = tool(s, "prepare_export", project_id=pid, line_ids=[ids[0]])
    assert failed and err["error"] == "unsupported_automation"
    assert not seen_export_posts
    legacy_all = call(s, "prepare_export", project_id=pid)
    assert seen_export_posts == [{"project_id": pid}]
    assert legacy_all["changes"]["audio_count"] == 9


def test_reviewed_pdd_survives_restart_in_mixed_queue(make_client, tmp_path):  # noqa: F811
    data = tmp_path / "restart"
    c = make_client(data_dir=data)
    pid, ids = setup_project(c, [{}])
    args = dict(project_id=pid, line_ids=ids, count=1, mode="add")
    messages = []
    s = start(c, lambda message: messages.append(message) or True)
    pdd = dict(**args, request_id="fast", model_kind="pdd4")
    error, failed = tool(s, "prepare_generation", **pdd)
    assert failed and error["error"]["error"]["code"] == "engine_not_configured"

    folder = tmp_path / "runtime"
    for subdir in (".git", "irodori_tts", "tokenizer"):
        (folder / subdir).mkdir(parents=True)
    (folder / ".git/HEAD").write_text(PDD4_COMMIT)
    for filename in ("python.exe", "weights", "tokenizer/tokenizer_config.json", "tokenizer/tokenizer.json"):
        (folder / filename).touch()
    c.patch("/api/v1/settings", json={"pdd4_dir": str(folder), "pdd4_python": str(folder / "python.exe"),
                                      "model_pdd4_path": str(folder / "weights")}).raise_for_status()
    c.post("/api/v1/generation/pause").raise_for_status()
    apply(s, call(s, "prepare_generation", **args, request_id="before"))
    quote = call(s, "prepare_generation", **pdd)
    assert quote["model_kind"] == "pdd4" and quote["lines"][0]["pending"] == 1
    s.tools.ask = lambda _: False
    refused(s, quote)
    assert len(call(s, "list_jobs")) == 1
    s.tools.ask = lambda message: messages.append(message) or True
    job = apply(s, call(s, "prepare_generation", **pdd))
    assert job["model_kind"] == "pdd4" and "PDD 4ステップ" in messages[-1]
    again = call(s, "prepare_generation", **args, request_id="fast")
    refused(s, again)
    apply(s, call(s, "prepare_generation", **args, request_id="after"))
    c.__exit__(None, None, None)
    c = make_client(data_dir=data)
    c.post("/api/v1/generation/resume").raise_for_status()
    wait_idle(c)
    assert c.get("/api/v1/settings").json()["model_kind"] == "normal"
    models = [json.loads(t["conditions_json"])["model"] for t in takes_of(c, ids[0])]
    assert [m["kind"] for m in models] == ["normal", "pdd4", "normal"]
    assert models[1]["num_steps"] == 4


def test_pdd_requires_matching_capability_and_preview(make_client, monkeypatch):  # noqa: F811
    s = start(make_client())
    args = dict(project_id="p", line_ids=["a"], request_id="q", model_kind="pdd4", count=1, mode="add")
    original = s.tools.client.call
    posts = []
    supported = False

    def simulate(method, path, body=None):
        if method == "POST":
            posts.append(body)
            return {"model_kind": "normal"}
        result = original(method, path, body)
        if not supported:
            result["automation"] = [a for a in result["automation"] if a != "production_pdd4"]
        return result

    monkeypatch.setattr(s.tools.client, "call", simulate)
    for supported in (False, True):
        error, failed = tool(s, "prepare_generation", **args)
        assert failed and error["error"] == "unsupported_automation"
        assert len(posts) == int(supported)
        assert not s.tools.pending
