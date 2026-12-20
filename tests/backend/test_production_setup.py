"""Synthetic production setup only. No live engine, credentials or reference files."""

import json
import threading
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_automation import call
from test_generation import container, wait_idle
from test_mcp import rpc, tool
from test_production import Local, apply, refused, start
from test_variants import batch

from app.engine.engine import VERIFIED_V5_COMMIT, fake_worker_command
from app.main import create_app
from app.mcp.server import Server, Tools
from app.services.character_service import CharacterService
from app.services.setup_files import Profile

CHECK = "check_production_readiness"
SETUP = "prepare_production_setup"
CSV = dict(filename="lines.csv", name="試験", import_request_id="csv1")


def audio(path, value):
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, 16000, 0, "NONE", ""))
        f.writeframes(bytes([value, 0]) * 16000)


def voice(name, key):
    return dict(
        display_name=name,
        voice_mode="reference",
        default_ref_set="通常",
        ref_sets=[dict(name="通常", assets=[key])],
    )


def request():
    return dict(
        setup_request_id="setup1",
        engine=dict(candidate_id="normal-local", policy="fill_missing"),
        speakers=[voice("かさね", "K.wav"), voice("うき", "uki")],
    )


@pytest.fixture
def profile(tmp_path):
    root = tmp_path / "runtime"
    for folder in (".git", "irodori_tts", "tokenizer"):
        (root / folder).mkdir(parents=True)
    (root / ".git/HEAD").write_text(VERIFIED_V5_COMMIT)
    for file in (
        "python.exe",
        "weights",
        "tokenizer/tokenizer_config.json",
        "tokenizer/tokenizer.json",
    ):
        (root / file).write_bytes(b"fixture")
    inbox = tmp_path / "wav"
    inbox.mkdir()
    audio(inbox / "K.wav", 1)
    audio(tmp_path / "U.wav", 2)
    return Profile(
        inbox,
        {"uki": tmp_path / "U.wav"},
        {
            "itts_v5_dir": str(root),
            "itts_v5_python": str(root / "python.exe"),
            "model_normal_path": str(root / "weights"),
        },
    )


def client(tmp_path, profile):
    app = create_app(
        tmp_path / "isolated",
        dist_dir=tmp_path / "empty",
        setup_profile=profile,
        worker_command=lambda _: fake_worker_command({"FAKE_WORKER_STEP_DELAY": "0"}),
    )
    return TestClient(app, base_url="http://127.0.0.1:18878")


@pytest.fixture
def c(tmp_path, profile):
    with client(tmp_path, profile) as current:
        directory = container(current).paths.data_dir / "production-inbox"
        directory.mkdir()
        (directory / "lines.csv").write_text(
            "ID,並び順,話者,セリフ,読み上げ,生成\n4,10,かさね,こんにちは,コンニチハ,\n5,20,うき,はい,,しない\n",
            encoding="utf-8-sig",
        )
        yield current


def test_start_resume_and_measure(c, profile):
    messages = []
    s = start(c, lambda msg: messages.append(msg) or True)
    args = dict(filename="lines.csv", speakers=["かさね", "うき"])
    first = call(s, CHECK, **args)
    assert first["script"]["excluded"] == ["5"] and not first["prepared"]
    stale = start(c)
    old = call(stale, "prepare_csv", **CSV)
    preview = call(s, SETUP, **request())
    assert not messages and not call(s, "list_speakers")
    assert str(profile.inbox) not in json.dumps(preview, ensure_ascii=False)
    result = apply(s, preview)
    assert len(result["speaker_ids"]) == 2 and "U.wav" in messages[0]
    refused(stale, old)
    assert not call(s, "list_projects")
    assert call(start(c), CHECK, **args, setup_request_id="setup1")["prepared"]
    again = call(s, SETUP, **request())
    assert again["changes"]["no_change"] and "review_id" not in again
    assert len(messages) == 1
    pid = apply(s, call(s, "prepare_csv", **CSV))["project_id"]
    res = call(start(c), CHECK, import_request_id="csv1")["receipts"]["import"]
    assert res["project_id"] == pid and res["current"]
    assert call(s, "prepare_csv", **CSV)["completed"]["project_id"] == pid
    assert tool(s, "prepare_csv", **(CSV | {"name": "other"}))[1]
    with container(c).db.readonly() as conn:
        ids = [r[0] for r in conn.execute("SELECT id FROM lines ORDER BY order_value")]
    checked = call(s, CHECK, project_id=pid, line_ids=ids[:1])
    assert checked["ready"] and checked["engine"]["auxiliary_cache"] == "not_checked"
    assert not call(s, CHECK, project_id=pid, line_ids=ids)["ready"]
    apply(s, call(s, "prepare_variants", **batch(pid, ids[:1])))
    wait_idle(c)
    assert len(messages) == 3
    resumed = start(c)

    def measure(name, **params):
        response = rpc(resumed, "tools/call", {"name": name, "arguments": params})["result"]
        assert not response["isError"]
        payload = response["content"][0]["text"]
        print(name, len(payload), "chars", len(payload.encode()), "bytes")
        return json.loads(payload)

    results = measure("get_request", request_id="first")
    takes = measure("list_takes", line_id=ids[0])
    assert len(takes) == 9 and {t["id"] for t in takes} == {
        t["take_id"] for v in results["variants"] for t in v["takes"]
    }
    assert all(not t["adopted"] and Path(t["path"]).is_file() for t in takes)
    assert not call(s, "list_takes", line_id=ids[1])


@pytest.mark.parametrize("operation", ["production_setup", "csv", "variants"])
@pytest.mark.parametrize("committed", [False, True])
def test_disconnect_at_apply(c, monkeypatch, operation, committed):
    from app.local_client import ToolError

    s = start(c)
    if operation == "production_setup":
        review = call(s, SETUP, **request())
    else:
        apply(s, call(s, SETUP, **request()))
        review = call(s, "prepare_csv", **CSV)
        if operation == "variants":
            pid = apply(s, review)["project_id"]
            line = call(s, "list_lines", project_id=pid)[0]
            review = call(s, "prepare_variants", **batch(pid, [line["id"]]))
    send = s.tools.client.call

    def disconnect(method, path, body=None):
        if method == "POST" and path.endswith("/" + operation):
            if committed:
                send(method, path, body)
            raise ToolError({"error": "lost_connection"})
        return send(method, path, body)

    monkeypatch.setattr(s.tools.client, "call", disconnect)
    assert tool(s, "apply_production", review_id=review["review_id"])[0]["error"] == "lost_connection"
    refused(s, review)
    fresh = start(c)
    refused(fresh, review)
    if operation == "variants":
        data, failed = tool(fresh, "get_request", request_id="first")
        assert failed is not committed
        if committed:
            assert len(data["job_ids"]) == 3
            wait_idle(c)
        assert len(call(fresh, "list_takes", line_id=line["id"])) == (9 if committed else 0)
    else:
        receipts = call(fresh, CHECK, setup_request_id="setup1", import_request_id="csv1")["receipts"]
        saved = receipts["setup" if operation == "production_setup" else "import"]
        assert (saved["current"] if saved else False) is committed


def test_three_handoffs_without_apply_responses(c, monkeypatch):
    """Only durable request IDs cross the boundary. Never forward a review."""
    messages = []

    def connect():
        return start(c, lambda msg: messages.append(msg) or True)

    first = connect()
    preview = call(first, SETUP, **request())
    refused(connect(), preview)
    apply(first, preview)  # Deliberately discard the response at every boundary.
    second = connect()
    refused(second, preview)
    assert call(second, CHECK, setup_request_id="setup1")["receipts"]["setup"]["current"]
    assert call(second, SETUP, **request())["changes"]["no_change"]
    assert len(call(second, "list_speakers")) == 2
    preview = call(second, "prepare_csv", **CSV)
    apply(second, preview)

    third = connect()
    refused(third, preview)
    receipts = call(third, CHECK, setup_request_id="setup1", import_request_id="csv1")["receipts"]
    assert receipts["setup"]["current"] and receipts["import"]["current"]
    pid = receipts["import"]["project_id"]
    assert [p["id"] for p in call(third, "list_projects")] == [pid]
    a, b = call(third, "list_lines", project_id=pid)
    assert a["generate"] and not b["generate"]
    entered, release = threading.Event(), threading.Event()
    runner = container(c).generation.runners["local"]
    run = runner.run

    def hold(*args, **kwargs):
        entered.set()
        assert release.wait(20)
        return run(*args, **kwargs)

    monkeypatch.setattr(runner, "run", hold)
    preview = call(third, "prepare_variants", **batch(pid, [a["id"]]))
    try:
        apply(third, preview)
        assert entered.wait(10)
        fourth = connect()
        refused(fourth, preview)
        active = call(fourth, "get_request", request_id="first")
        assert active["project_id"] == pid and len(active["job_ids"]) == 3
        assert any(v["status"] == "running" for v in active["variants"])
        progress = call(fourth, "get_request_summary", project_id=pid, request_id="first", view="progress")
        assert not progress["finished"] and progress["status"] == "running"
        assert progress["jobs"] == {"running": 1, "queued": 2} and progress["saved"] == 0
    finally:
        release.set()
    wait_idle(c)
    final = call(fourth, "get_request", request_id="first")
    assert final["job_ids"] == active["job_ids"]
    rows = call(fourth, "list_takes", line_id=a["id"])
    assert len(messages) == 3 and len(rows) == 9
    assert {t["id"] for t in rows} == {
        t["take_id"] for v in final["variants"] for t in v["takes"]
    }
    assert not call(fourth, "list_takes", line_id=b["id"])
    assert all(not t["adopted"] and t["rating"] is None for t in rows)


def test_add_wav_live(c, profile):
    s = start(c)
    apply(s, call(s, SETUP, **request()))
    audio(profile.inbox / "later.wav", 3)
    preview = call(s, SETUP, setup_request_id="later", speakers=[voice("追加", "later.wav")])
    assert not preview["changes"]["engine_fields"]
    apply(s, preview)
    assert len(call(s, "list_speakers")) == 3


def test_disabled_and_scope(tmp_path):
    with client(tmp_path, None) as c:
        s = start(c)
        assert not call(s, CHECK)["setup_enabled"] and tool(s, SETUP, **request())[1]
        for readonly in (True, False):
            direct = Server(Tools(Local(c)), read_only=readonly)
            assert tool(direct, SETUP, **request())[1] and tool(direct, CHECK)[1]


@pytest.mark.parametrize(
    "key", ["../U.wav", "NUL.wav", "\\\\host\\U.wav", "K.wav:alt", "a/b.wav", "bad.wav", "link.wav"]
)
def test_sources(c, profile, key):
    (profile.inbox / "bad.wav").write_bytes(b"RIFF")
    if key == "link.wav":
        (profile.inbox / "link.wav").hardlink_to(profile.files["uki"])
    assert tool(start(c), SETUP, setup_request_id="bad", speakers=[voice("A", key)])[1]


def test_changed(c, profile):
    s = start(c)
    for path in [profile.inbox / "K.wav", Path(profile.engine["itts_v5_python"])]:
        p = call(s, SETUP, **request())
        audio(path, 5)
        refused(s, p)
        refused(s, p)
    assert not call(s, "list_speakers")
    assert not container(c).settings.get_all()["itts_v5_dir"]


def test_rollback(c, monkeypatch):
    s = start(c)
    old = CharacterService._store_clip

    def fail(*args):
        old(*args)
        raise OSError("full")

    with monkeypatch.context() as patch:
        patch.setattr(CharacterService, "_store_clip", fail)
        refused(s, call(s, SETUP, **request()))
    assert not list(container(c).paths.characters_dir.rglob("*.wav"))
    assert not call(s, "list_speakers") and not container(c).settings.get_all()["itts_v5_dir"]
    apply(s, call(s, SETUP, **request()))


def test_duplicate_refusal_conflict(c):
    s = start(c, lambda _: False)
    refused(s, call(s, SETUP, **request()))
    assert not call(s, "list_speakers")
    s = start(c)
    args = request()
    args["speakers"][0]["ref_sets"][0]["assets"].append("K.wav")
    assert "duplicate_audio" in call(s, SETUP, **args)["changes"]["blocking_issues"]
    apply(s, call(s, "prepare_csv", **CSV))
    blocked = call(s, SETUP, **request())
    assert (
        "review_id" not in blocked
        and "affects_projects:かさね" in blocked["changes"]["blocking_issues"]
    )


def test_restart(tmp_path, profile):
    spec = dict(
        setup_request_id="voice",
        speakers=[dict(display_name="A", voice_mode="voice_caption", voice_caption="低い声")],
    )
    with client(tmp_path, profile) as c:
        s = start(c)
        apply(s, call(s, SETUP, **spec))
    with client(tmp_path, profile) as c:
        s = start(c)
        assert call(s, CHECK, setup_request_id="voice")["receipts"]["setup"]["current"]
        assert call(s, SETUP, **spec)["changes"]["no_change"]
        assert tool(s, SETUP, **request() | {"setup_request_id": "voice"})[1]


def test_parallel_apply(c):
    from concurrent.futures import ThreadPoolExecutor

    a, b = start(c), start(c)
    quotes = [(s, call(s, SETUP, **request())) for s in (a, b)]
    with ThreadPoolExecutor(2) as pool:
        errors = list(
            pool.map(
                lambda x: tool(x[0], "apply_production", review_id=x[1]["review_id"])[1], quotes
            )
        )
    assert sorted(errors) == [False, True]
    assert len(call(a, "list_speakers")) == 2
    with container(c).db.readonly() as conn:
        assert (
            conn.execute(
                "SELECT COUNT(*) FROM activity WHERE action='production_setup'"
            ).fetchone()[0]
            == 1
        )


def test_quarantine(c):
    folder = container(c).paths.characters_dir / ("a" * 36)
    folder.mkdir()
    (folder / "setup.pending").write_bytes(b"1")
    s = start(c)
    assert "incomplete_setup_files" in call(s, SETUP, **request())["changes"]["blocking_issues"]
    assert "incomplete_setup_files" in [i["code"] for i in call(s, CHECK)["blocking_issues"]]
    assert (folder / "setup.pending").is_file()


def test_limits_and_expiry(c):
    import time

    s = start(c)
    args = request()
    assert tool(s, SETUP, **args, preview_token="x")[1]
    assert tool(s, SETUP, **args, python="x")[1]
    assert tool(s, SETUP, **(args | {"speakers": [voice(str(i), "K.wav") for i in range(11)]}))[1]
    p = call(s, SETUP, **args)
    k = p["review_id"]
    s.tools.pending[k] = (time.monotonic() - 901, *s.tools.pending[k][1:])
    refused(s, p)
    assert not call(s, "list_speakers")
    s.tools.enabled = False
    assert tool(s, SETUP, **args)[1]


def test_missing_and_conflicting(c):
    s = start(c)
    apply(s, call(s, SETUP, **request()))
    conflict = call(s, SETUP, setup_request_id="other", speakers=[voice("かさね", "uki")])
    assert (
        "speaker_conflict:かさね" in conflict["changes"]["blocking_issues"]
        and "review_id" not in conflict
    )
    clip = next(container(c).paths.characters_dir.rglob("*.wav"))
    clip.write_bytes(b"truncated")
    status = call(s, CHECK, setup_request_id="setup1", speakers=["かさね", "うき"])
    assert not status["receipts"]["setup"]["current"] and not status["prepared"]
    assert any(i["code"] == "invalid_reference" for i in status["blocking_issues"])


def test_worker_resync(c, monkeypatch):
    def fail(*args):
        raise RuntimeError

    monkeypatch.setattr(container(c).generation.engine, "stop_if_changed", fail)
    s = start(c)
    assert apply(s, call(s, SETUP, **request()))["warning"] == "saved_check_worker"
    assert call(s, SETUP, **request())["changes"]["no_change"]


def test_multiple_sets_no_implicit_replacement(c, profile):
    s = start(c)
    speakers = request()["speakers"]
    speakers[0]["ref_sets"].append(dict(name="別", assets=["uki"]))
    speakers[0]["default_ref_set"] = "別"
    spec = dict(setup_request_id="groups", speakers=speakers)
    p = call(s, SETUP, **spec)
    assert p["changes"]["warnings"] == ["shared_audio:uki"]
    apply(s, p)
    assert call(s, CHECK, speakers=["かさね"])["speakers"][0]["group"] == "別"
    assert call(s, SETUP, **spec)["changes"]["no_change"]
    speakers[0]["default_ref_set"] = "通常"
    assert "review_id" not in call(s, SETUP, setup_request_id="changed", speakers=speakers)


def test_preflight_path_budget(tmp_path, profile):
    with client(tmp_path / ("x" * max(1, 150 - len(str(tmp_path)))), profile) as c:
        result = call(start(c), SETUP, **request())
        assert "storage_path_invalid" in result["changes"]["blocking_issues"]
        assert "review_id" not in result


def test_bounds_and_settings_conflict(c, profile):
    s = start(c)
    args = request()
    args["speakers"][0]["ref_sets"][0]["assets"] = ["K.wav"] * 20
    assert tool(s, SETUP, **args)[1]
    container(c).settings.update({"model_normal_path": str(profile.inbox / "different")})
    assert "engine_conflict" in call(s, SETUP, **request())["changes"]["blocking_issues"]
    assert not call(s, "list_speakers")
