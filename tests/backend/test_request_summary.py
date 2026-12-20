"""New production-only views, measured on a real SQLite database with a fake worker."""

import json
from pathlib import Path

import pytest
from test_automation import call
from test_generation import container, make_client, wait_idle  # noqa: F401
from test_mcp import Server, Tools, rpc, tool
from test_production import Local, apply, start
from test_variants import batch, project

SUMMARY = "get_request_summary"


def text(server, name, **args):
    result = rpc(server, "tools/call", {"name": name, "arguments": args})["result"]
    assert not result["isError"], result
    return result["content"][0]["text"].encode()


def flatten(report):
    return [take for group in report["variants"] for take in group["takes"]]


@pytest.mark.parametrize("kind", ["normal", "pdd4"])
def test_bounded_summary(make_client, tmp_path, kind):  # noqa: F811
    c = make_client({"FAKE_WORKER_STEP_DELAY": "0"})
    pid, ids = project(c, tmp_path, kind)
    s = start(c)
    args = batch(pid, ids[:1], kind=kind)
    args["lines"][0]["variants"][0]["base_seed"] = 2**61 + 1
    apply(s, call(s, "prepare_variants", **args))
    wait_idle(c)
    s = start(c, lambda _: pytest.fail("read requested confirmation"))
    query = dict(project_id=pid, request_id="first")
    progress = text(s, SUMMARY, **query, view="progress")
    assert len(progress) <= 500 and json.loads(progress) == {
        "request_id": "first",
        "status": "done",
        "total": 9,
        "finished": True,
        "saved": 9,
        "remaining": 0,
        "jobs": {"done": 3},
    }
    query["view"] = "takes"
    payload = text(s, SUMMARY, **query)
    old = text(s, "get_request", request_id="first")
    files = text(s, "list_takes", line_id=ids[0])
    print(kind, "progress", len(progress), "takes", len(payload), "old", len(old) + len(files))
    assert len(payload) < len(old) + len(files)
    report = json.loads(payload)
    assert report["model_kind"] == kind
    takes = flatten(report)
    rows = {r["id"]: r for r in json.loads(files)}
    assert len(takes) == len(rows) == 9
    for v, prev in zip(report["variants"], json.loads(old)["variants"], strict=True):
        assert report["runtime"] == prev["runtime"]
        for key in ("job_id", "line_id", "variant_id", "speed", "style_caption"):
            assert v[key] == prev[key]
        for t, original in zip(v["takes"], prev["takes"], strict=True):
            row = rows[t["take_id"]]
            assert t["seed"] == str(original["seed"]) and t["take_id"] == original["take_id"]
            assert t["duration"] == row["duration"] and t["adopted"] == row["adopted"]
            assert t["path"] == row["path"] and Path(t["path"]).is_file()
    pair = [takes[3], takes[5]]
    subset = call(s, SUMMARY, **query, take_ids=[t["take_id"] for t in pair])
    assert flatten(subset) == pair and subset["saved"] == 9
    assert len(subset["variants"]) == 1
    if kind != "normal":
        return

    # Unrelated rows on the same line must never inflate the payload.
    db = container(c).db
    with db.readonly() as conn:
        sample = dict(conn.execute("SELECT * FROM takes LIMIT 1").fetchone())
    for start_no, count in [(0, 9), (9, 100), (100, 1000)]:
        with db.transaction() as conn:
            for i in range(start_no, count):
                sample.update(
                    id=f"other{i}",
                    take_no=i + 100,
                    file_rel_path=f"other{i}.wav",
                    job_id=None,
                    task_id=None,
                )
                conn.execute(
                    f"INSERT INTO takes ({','.join(sample)}) VALUES ({','.join('?' for _ in sample)})",
                    tuple(sample.values()),
                )
        assert text(s, SUMMARY, **query) == payload
        print(
            "unrelated",
            count,
            "new",
            len(payload),
            "old",
            len(old) + len(text(s, "list_takes", line_id=ids[0])),
        )

    started = start(c)
    apply(started, call(started, "prepare_variants", **batch(pid, ids[:1], (3,), "more")))
    wait_idle(c)
    more = flatten(call(s, SUMMARY, **(query | {"request_id": "more"})))
    assert len(more) == 3 and text(s, SUMMARY, **query) == payload
    tid = takes[0]["take_id"]
    for changes in [
        {"take_ids": []},
        {"take_ids": [tid, tid]},
        {"take_ids": [tid, more[0]["take_id"]]},
        {"take_ids": ["unknown"]},
        {"take_ids": [str(i) for i in range(51)]},
        {"project_id": "other"},
        {"request_id": "unknown"},
        {"unexpected": True},
        {"view": "progress", "take_ids": [tid]},
        {"view": "unknown"},
    ]:
        assert tool(s, SUMMARY, **(query | changes))[1]
    for read_only in (True, False):
        other = Server(Tools(Local(c)), read_only=read_only)
        assert SUMMARY not in {t["name"] for t in rpc(other, "tools/list")["result"]["tools"]}
        assert tool(other, SUMMARY, **query)[1]


def test_summary_unavailable_and_conflicts(make_client, tmp_path, monkeypatch):  # noqa: F811
    c = make_client({"FAKE_WORKER_STEP_DELAY": "0"})
    pid, ids = project(c, tmp_path)
    s = start(c)
    apply(s, call(s, "prepare_variants", **batch(pid, ids[:1])))
    wait_idle(c)
    query = dict(project_id=pid, request_id="first", view="takes")
    first = flatten(call(s, SUMMARY, **query))
    db = container(c).db
    with db.transaction() as conn:
        for i, change in enumerate(
            [
                "rejected=1",
                "file_deleted_at='date'",
                "seed=seed+1",
                "file_rel_path='../outside.wav'",
                "file_rel_path='not-in-takes.wav'",
            ]
        ):
            conn.execute(f"UPDATE takes SET {change} WHERE id=?", (first[i]["take_id"],))
    Path(first[5]["path"]).rename(tmp_path / "moved.wav")
    denied = Path(first[6]["path"])
    real = Path.open

    def guard(path, *args, **kwargs):
        if path == denied:
            raise PermissionError
        return real(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guard)
    checked = flatten(call(s, SUMMARY, **query))
    assert [t["unavailable"] for t in checked[:7]] == [
        "rejected",
        "deleted",
        "mismatch",
        "outside",
        "outside",
        "missing",
        "unreadable",
    ]
    assert all("path" not in t for t in checked[:7])
    assert checked[7:] == first[7:]
    with db.transaction() as conn:
        conn.execute("UPDATE generation_jobs SET done_count=0")
    assert tool(s, SUMMARY, **query)[1]
    container(c).production_instance = "f" * 32
    assert tool(s, SUMMARY, **query)[0]["error"] == "verify_connection"
