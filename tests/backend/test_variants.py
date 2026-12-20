"""Fixed production batches, isolated API and fake worker only."""

import hashlib
import json
import threading

import pytest
from test_automation import call
from test_generation import container, jobs_of, make_client, setup_project, takes_of, wait_idle  # noqa: F401
from test_mcp import AppThroughTestClient, Server, Tools, tool
from test_production import apply, refused, start

from app.engine.engine import PDD4_COMMIT, VERIFIED_V5_COMMIT


def runtime(c, tmp_path, kind="normal"):
    folder = tmp_path / kind
    for subdir in (".git", "irodori_tts", "tokenizer"):
        (folder / subdir).mkdir(parents=True, exist_ok=True)
    prefix = "pdd4" if kind == "pdd4" else "itts_v5"
    (folder / ".git/HEAD").write_text(PDD4_COMMIT if kind == "pdd4" else VERIFIED_V5_COMMIT)
    for filename in (
        "python.exe",
        "weights",
        "tokenizer/tokenizer_config.json",
        "tokenizer/tokenizer.json",
    ):
        (folder / filename).touch()
    settings = {
        prefix + "_dir": str(folder),
        prefix + "_python": str(folder / "python.exe"),
        f"model_{kind}_path": str(folder / "weights"),
    }
    c.patch("/api/v1/settings", json=settings).raise_for_status()


def project(c, tmp_path, kind="normal"):
    runtime(c, tmp_path, kind)
    pid, ids = setup_project(c, [{"reading": "みて", "speed": 1.0}, {"text": "返事"}])
    with container(c).db.transaction() as conn:
        conn.execute("UPDATE ref_clips SET sha256=?", (hashlib.sha256(b"RIFF").hexdigest(),))
    return pid, ids


def batch(pid, ids, sizes=(3, 3, 3), name="first", kind="normal"):
    return dict(
        project_id=pid,
        request_id=name,
        model_kind=kind,
        lines=[
            dict(
                line_id=lid,
                variants=[
                    dict(
                        variant_id=f"V{i}",
                        speed=1.1 + i / 100,
                        style_caption=f"演技{i}",
                        count=n,
                        base_seed=12345,
                    )
                    for i, n in enumerate(sizes)
                ],
            )
            for lid in ids
        ],
    )


@pytest.mark.parametrize("kind", ["normal", "pdd4"])
def test_variant_identity(make_client, tmp_path, kind):  # noqa: F811
    c = make_client({"FAKE_WORKER_STEP_DELAY": "0"})
    pid, ids = project(c, tmp_path, kind)
    messages = []
    s = start(c, lambda msg: messages.append(msg) or True)
    args = batch(pid, ids[:1], kind=kind)
    before = call(s, "get_line", project_id=pid, line_id=ids[0])
    preview = call(s, "prepare_variants", **args)
    assert preview["total"] == 9 and not jobs_of(c)
    receipt = apply(s, preview)
    refused(s, preview)
    assert len(messages) == 1 and "3案・追加9本" in messages[0] and "演技2" in messages[0]
    wait_idle(c)
    report = call(start(c), "get_request", request_id="first")
    assert report["job_ids"] == receipt["job_ids"] and len(report["variants"]) == 3
    assert not takes_of(c, ids[1])
    rows = {r["id"]: r for r in takes_of(c, ids[0])}
    assert len(rows) == 9, report
    for i, entry in enumerate(report["variants"]):
        assert entry["variant_id"] == f"V{i}" and entry["status"] == "done"
        assert entry["saved"] == 3 and entry["remaining"] == 0
        for k, t in enumerate(entry["takes"]):
            assert t["index"] == k and "mismatch" not in t
            row = rows[t["take_id"]]
            assert (
                row["job_id"] == entry["job_id"] and t["seed"] == row["seed"] == 12345 + k * 100000
            )
            conditions = json.loads(row["conditions_json"])
            assert conditions["model"]["kind"] == kind
            assert conditions["speed"] == entry["speed"]
            assert conditions["request"]["duration_scale"] == 1 / entry["speed"]
            assert conditions["request"]["style_caption"] == f"演技{i}"
            assert conditions["variant"]["id"] == entry["variant_id"]
    after = call(s, "get_line", project_id=pid, line_id=ids[0])
    for key in ("text", "reading", "speaker", "speed", "style_caption", "adopted_take_id"):
        assert after[key] == before[key]
    assert after["adopted_variant"] is None and not after["stale"]
    assert c.get("/api/v1/settings").json()["model_kind"] == "normal"
    assert tool(s, "prepare_variants", **args)[1]
    if kind == "pdd4":
        c.post(f"/api/v1/lines/{ids[0]}/adopt", json={"take_id": next(iter(rows))}).raise_for_status()
        adopted = call(s, "get_line", project_id=pid, line_id=ids[0])
        assert adopted["adopted_variant"]["model_kind"] == "pdd4"
        assert "model" in adopted["stale"]


def test_boundaries(make_client, tmp_path):  # noqa: F811
    c = make_client()
    pid, ids = project(c, tmp_path)
    foreign, other = setup_project(c, [{}], with_character=False)
    s = start(c)
    args = batch(pid, ids[:1])
    for invalid in [
        batch(pid, ids, (13, 13)),
        batch(pid, ids, (1,) * 11),
        batch(pid, ids, (21,)),
        batch(pid, ids[:1] * 2),
        batch(pid, other),
        batch(foreign, ids),
        batch(pid, ids, (0,)),
        {**args, "preview_token": "anything"},
        {**args, "folder": "other"},
        {**args, "model_kind": "int8"},
    ]:
        assert tool(s, "prepare_variants", **invalid)[1]
    for mode in (True, False):
        assert tool(
            Server(Tools(AppThroughTestClient(c)), read_only=mode), "prepare_variants", **args
        )[1]
    denied = start(c, lambda _: False)
    refused(denied, call(denied, "prepare_variants", **args))
    preview = call(s, "prepare_variants", **args)
    with container(c).db.transaction() as conn:
        conn.execute("UPDATE lines SET speed=1.2 WHERE id=?", (ids[0],))
    refused(s, preview)
    assert jobs_of(c) == []
    (container(c).paths.characters_dir / "akari/refs/a.wav").write_bytes(b"changed")
    assert tool(s, "prepare_variants", **args)[1]


@pytest.mark.parametrize("outcome", ["done", "failed", "canceled"])
def test_overlapping_refill_progress(make_client, tmp_path, monkeypatch, outcome):  # noqa: F811
    from app.engine.client import WorkerReplyError

    c = make_client({"FAKE_WORKER_STEP_DELAY": "0"})
    pid, ids = project(c, tmp_path)
    gen = container(c).generation
    runner = gen.runners["local"]
    run = runner.run
    holding, release = threading.Event(), threading.Event()

    def simulate(task, *args, **kwargs):
        if task["first_index"] and task["base_seed"] == 12345:
            raise WorkerReplyError("TEST")
        if task["base_seed"] == 777:
            holding.set()
            assert release.wait(20)
        if task["base_seed"] == 412345 and outcome != "done":
            raise WorkerReplyError("CANCELED" if outcome == "canceled" else "TEST")
        return run(task, *args, **kwargs)

    monkeypatch.setattr(runner, "run", simulate)
    s = start(c)
    args = batch(pid, ids[:1], (6,))
    extra = batch(pid, ids[1:], (1,))["lines"][0]
    extra["variants"][0]["base_seed"] = 777
    args["lines"].append(extra)
    apply(s, call(s, "prepare_variants", **args))
    try:
        assert holding.wait(15)
        first = call(s, "get_request", request_id="first")["variants"][0]
        assert first["status"] == "failed" and first["remaining"] == 2
        refill = batch(pid, ids[:1], (2,), "refill")
        item = refill["lines"][0]["variants"][0]
        del item["base_seed"]
        item["resume_job_id"] = first["job_id"]
        apply(s, call(s, "prepare_variants", **refill))
        assert gen.status()["takes"] == {"done": 4, "total": 7}
    finally:
        release.set()
    status = wait_idle(c)
    old = call(s, "get_request", request_id="first")["variants"][0]
    new = call(s, "get_request", request_id="refill")["variants"][0]
    assert old["status"] == "failed" and old["replaced_by"] == new["job_id"]
    assert new["status"] == outcome
    assert [len(takes_of(c, lid)) for lid in ids] == [6 if outcome == "done" else 4, 1]
    assert status["jobs"]["failed"] == int(outcome == "failed")
    assert status["eta_sec"] is None
    assert status["takes"] == {"done": 7 if outcome == "done" else 5,
                               "total": 5 if outcome == "canceled" else 7}
    assert status["lines"] == {"done": 2 if outcome == "done" else 1, "total": 2}


def test_partial_resume(make_client, tmp_path, monkeypatch):  # noqa: F811
    from app.engine.client import WorkerReplyError

    c = make_client({"FAKE_WORKER_STEP_DELAY": "0"})
    pid, ids = project(c, tmp_path)
    runner = container(c).generation.runners["local"]
    real = runner.run

    def fail_second_chunk(task, *args, **kwargs):
        if task["first_index"] and task["base_seed"] == 12345:
            raise WorkerReplyError("TEST")
        return real(task, *args, **kwargs)

    monkeypatch.setattr(runner, "run", fail_second_chunk)
    s = start(c)
    args = batch(pid, ids[:1], (1, 6, 1))
    apply(s, call(s, "prepare_variants", **args))
    status = wait_idle(c)
    assert status["jobs"]["failed"] == 1 and status["eta_sec"] is None
    report = call(s, "get_request", request_id="first")
    a, b, d = report["variants"]
    assert a["status"] == d["status"] == "done"
    assert b["status"] == "failed" and b["saved"] == 4 and b["remaining"] == 2
    progress = call(s, "get_request_summary", project_id=pid, request_id="first", view="progress")
    assert progress["finished"] and progress["status"] == "failed"
    assert progress["remaining"] == 2 and progress["issues"][0]["job_id"] == b["job_id"]
    assert c.post(f"/api/v1/projects/{pid}/jobs/{b['job_id']}/retry").status_code == 409
    assert c.post(f"/api/v1/generation/jobs/{b['job_id']}/retry").status_code == 409
    args["request_id"] = "again"
    v = args["lines"][0]["variants"][1]
    args["lines"][0]["variants"] = [v]
    del v["base_seed"]
    v.update(resume_job_id=b["job_id"], count=3)
    assert tool(s, "prepare_variants", **args)[1]
    v["count"] = 2
    recovery = start(c)
    apply(recovery, call(recovery, "prepare_variants", **args))
    wait_idle(c)
    new = call(recovery, "get_request", request_id="again")["variants"][0]
    assert new["status"] == "done"
    assert [(t["index"], t["seed"]) for t in new["takes"]] == [(4, 412345), (5, 512345)]
    assert len(takes_of(c, ids[0])) == 8
    assert tool(s, "prepare_variants", **{**args, "request_id": "third"})[1]
    assert call(s, "get_request", request_id="first")["variants"][1]["replaced_by"] == new["job_id"]


def test_conflict_expiration_and_restart(make_client, tmp_path):  # noqa: F811
    from concurrent.futures import ThreadPoolExecutor

    data = tmp_path / "restart"
    c = make_client(data_dir=data)
    pid, ids = project(c, tmp_path)
    c.post("/api/v1/generation/pause").raise_for_status()
    args = batch(pid, ids[:1], (1,))
    s = start(c)
    p = call(s, "prepare_variants", **args)
    key = p["review_id"]
    s.tools.pending[key] = (0 - 901, *s.tools.pending[key][1:])
    refused(s, p)
    assert not jobs_of(c)
    servers = [start(c), start(c)]
    quotes = [call(server, "prepare_variants", **args) for server in servers]
    with ThreadPoolExecutor(2) as pool:
        r1, r2 = pool.map(apply, servers, quotes)
    assert r1 == r2 and len(jobs_of(c)) == 1
    assert tool(s, "prepare_variants", **batch(pid, ids[:1], (2,)))[1]
    second = batch(pid, ids[1:], (1,), "second")
    apply(s, call(s, "prepare_variants", **second))
    c.patch(f"/api/v1/lines/{ids[1]}", json={"style_caption": "changed"}).raise_for_status()
    c.__exit__(None, None, None)
    c = make_client(data_dir=data)
    runtime(c, tmp_path)
    assert not takes_of(c, ids[0])
    c.post("/api/v1/generation/resume").raise_for_status()
    wait_idle(c)
    assert len(takes_of(c, ids[0])) == 1 and not takes_of(c, ids[1])
    assert (
        call(start(c), "get_request", request_id="second")["variants"][0]["error"]
        == "preview_changed"
    )


def test_adopted_variant_preserves_real_warnings(make_client, tmp_path):  # noqa: F811
    c = make_client()
    pid, ids = project(c, tmp_path)
    s = start(c)
    lid = ids[0]
    apply(s, call(s, "prepare_variants", **batch(pid, ids[:1], (1, 1))))
    wait_idle(c)
    rows = takes_of(c, lid)

    def line():
        return call(s, "get_line", project_id=pid, line_id=lid)

    def adopt(tid):
        c.post(f"/api/v1/lines/{lid}/adopt", json={"take_id": tid}).raise_for_status()

    def patch(**fields):
        c.patch(f"/api/v1/lines/{lid}", json=fields).raise_for_status()

    def acknowledge():
        c.post(
            f"/api/v1/projects/{pid}/lines/bulk", json={"line_ids": [lid], "action": "ack_stale"}
        ).raise_for_status()

    assert line()["adopted_variant"] is None
    assert not line()["stale"]
    original_text = line()["text"]
    patch(text="未採用の変更")
    assert line()["stale"] == ["original"]
    acknowledge()
    assert not line()["stale"]
    adopt(rows[0]["id"])
    assert line()["stale"] == ["original"]
    patch(text=original_text)
    assert line()["stale"] == [] and line()["adopted_variant"]["id"] == "V0"
    assert call(s, "prepare_export", project_id=pid)["changes"]["stale_count"] == 0
    patch(speed=1.05)
    assert line()["stale"] == ["speed"]
    patch(speed=1.1)
    assert not line()["stale"]
    patch(speed=1.0, text="原文のみ変更")
    assert line()["stale"] == ["original"]
    assert call(s, "prepare_export", project_id=pid)["changes"]["stale_count"] == 1
    acknowledge()
    assert not line()["stale"]
    adopt(rows[1]["id"])
    assert line()["stale"] == ["original"]
    patch(reading="かわった", style_caption="別の演技")
    assert set(line()["stale"]) >= {"original", "reading", "text", "style"}
    with container(c).db.transaction() as conn:
        conn.execute("UPDATE ref_clips SET sha256='changed'")
    assert "voice" in line()["stale"]
    adopt(None)
    assert line()["adopted_variant"] is None
    assert "style" in line()["stale"] and "voice" in line()["stale"]


def test_multiline_review_and_50_takes(make_client, tmp_path):  # noqa: F811
    import wave
    from pathlib import Path

    c = make_client({"FAKE_WORKER_STEP_DELAY": "0"})
    pid, ids = project(c, tmp_path)
    messages = []
    s = start(c, lambda msg: messages.append(msg) or True)
    args = batch(pid, ids, (3, 2) * 5)
    args["lines"][1]["variants"][-1]["style_caption"] = "最後の指示"
    p = call(s, "prepare_variants", **args)
    assert p["total"] == 50 and p["variant_count"] == 20
    apply(s, p)
    assert len(messages) == 1 and "最後の指示" in messages[0] and messages[0].count("シード") == 20
    wait_idle(c)
    recovered = start(c)
    report = call(recovered, "get_request", request_id="first")
    unique = set()
    for lid in ids:
        files = {t["id"]: t for t in call(recovered, "list_takes", line_id=lid)}
        assert len(files) == 25
        for v in report["variants"]:
            if v["line_id"] != lid:
                continue
            assert v["saved"] == v["count"] and v["status"] == "done"
            for t in v["takes"]:
                file = files[t["take_id"]]
                path = Path(file["path"]).resolve(strict=True)
                assert (
                    path.is_relative_to(container(c).paths.data_dir.resolve())
                    and not file["adopted"]
                )
                with wave.open(str(path)) as audio:
                    assert abs(audio.getnframes() / audio.getframerate() - file["duration"]) < 0.001
                unique.add(t["take_id"])
    assert len(unique) == 50
    summary = call(recovered, "get_request_summary", project_id=pid, request_id="first",
                   view="takes", take_ids=sorted(unique))
    assert len(summary["variants"]) == 20
    assert {t["take_id"] for v in summary["variants"] for t in v["takes"] if "path" in t} == unique
    long = batch(pid, ids, (1,), "large")
    for row in long["lines"]:
        row["variants"][0]["style_caption"] = "長" * 3200
    assert tool(s, "prepare_variants", **long)[0]["error"] == "split_variant_review"
    assert len(jobs_of(c)) == 20


def test_existing_takes_history_copy_and_add_one(make_client, tmp_path):  # noqa: F811
    from test_history import apply as history
    from test_history import change

    c = make_client({"FAKE_WORKER_STEP_DELAY": "0"})
    pid, ids = project(c, tmp_path)
    s = start(c)
    apply(
        s,
        call(
            s,
            "prepare_generation",
            project_id=pid,
            line_ids=ids,
            count=4,
            mode="add",
            request_id="old",
        ),
    )
    wait_idle(c)
    for lid in ids:
        tid = takes_of(c, lid)[0]["id"]
        c.patch(f"/api/v1/takes/{tid}", json={"rating": 5}).raise_for_status()
        c.post(f"/api/v1/lines/{lid}/adopt", json={"take_id": tid}).raise_for_status()

    def snapshot():
        with container(c).db.readonly() as conn:
            lines = [tuple(row) for row in conn.execute("SELECT * FROM lines ORDER BY id")]
        saved = [r for lid in ids for r in takes_of(c, lid)[:4]]
        return (
            lines,
            saved,
            [
                hashlib.sha256(
                    (container(c).paths.data_dir / r["file_rel_path"]).read_bytes()
                ).digest()
                for r in saved
            ],
        )

    before = snapshot()
    args = batch(pid, ids[:1])
    apply(s, call(s, "prepare_variants", **args))
    wait_idle(c)
    args["request_id"] = "another"
    v = args["lines"][0]["variants"][1]
    v.update(count=1)
    del v["base_seed"]
    args["lines"][0]["variants"] = [v]
    apply(s, call(s, "prepare_variants", **args))
    wait_idle(c)
    assert before == snapshot() and [len(takes_of(c, lid)) for lid in ids] == [14, 4]
    initial = {"adopted_take_id": takes_of(c, ids[0])[0]["id"]}
    chosen = {"adopted_take_id": takes_of(c, ids[0])[-1]["id"]}
    for old, new in ((initial, chosen), (chosen, initial), (initial, chosen)):
        history(c, pid, change(ids[0], old, new)).raise_for_status()
        row = call(s, "get_line", project_id=pid, line_id=ids[0])
        assert bool(row["adopted_variant"]) == (new == chosen) and not row["stale"]
    copy = (
        c.post(f"/api/v1/projects/{pid}/duplicate", json={"copy_takes": True})
        .raise_for_status()
        .json()
    )
    row = c.get(f"/api/v1/projects/{copy['id']}/lines").json()["lines"][0]
    assert row["adopted_variant"]["id"] == "V1" and not row["stale"]
    assert row["adopted_take_id"] != chosen["adopted_take_id"]


def test_asymmetric_batch_and_midflight_edit(make_client, tmp_path, monkeypatch):  # noqa: F811
    c = make_client({"FAKE_WORKER_STEP_DELAY": "0"})
    pid, ids = project(c, tmp_path)
    s = start(c)
    args = batch(pid, ids)
    args["lines"][1] = batch(pid, ids[1:], (1, 2))["lines"][0]
    runner = container(c).generation.runners["local"]
    run = runner.run

    def edit_once(task, *a, **kw):
        out = run(task, *a, **kw)
        if task["line_id"] == ids[0]:
            c.patch(f"/api/v1/lines/{ids[0]}", json={"reading": "変えた"}).raise_for_status()
        return out

    monkeypatch.setattr(runner, "run", edit_once)
    p = call(s, "prepare_variants", **args)
    assert p["total"] == 12
    apply(s, p)
    wait_idle(c)
    report = call(s, "get_request", request_id="first")
    assert [v["saved"] for v in report["variants"]] == [3, 0, 0, 1, 2]
    assert [v["error"] for v in report["variants"]] == ["preview_changed"] * 3 + [None] * 2
