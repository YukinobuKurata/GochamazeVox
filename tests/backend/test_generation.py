from __future__ import annotations

import hashlib
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.db.database import loads_json
from app.domain.audio_io import FakeMp3Codec, use_codec_for_tests
from app.engine.client import WorkerReplyError
from app.engine.engine import fake_worker_command
from app.main import create_app
from app.services import generation_prepare, repo, take_files


@pytest.fixture
def make_client(tmp_path: Path) -> Iterator[Callable[..., TestClient]]:
    clients: list[TestClient] = []

    def make(env: dict[str, str] | None = None, data_dir: Path | None = None) -> TestClient:
        app = create_app(
            data_dir or tmp_path / "data", dist_dir=tmp_path / "no-dist",
            worker_command=lambda _settings: fake_worker_command(env),
        )
        client = TestClient(app, base_url="http://127.0.0.1:8766")
        client.__enter__()
        clients.append(client)
        client.patch("/api/v1/settings", json={"model_normal_path": "Z:/gochamazevox-test-fixtures/model.safetensors"})
        return client

    yield make
    for client in clients:
        client.__exit__(None, None, None)


def container(client: TestClient) -> Any:
    return client.app.state.container


def setup_project(client: TestClient, lines: list[dict[str, Any]], with_character: bool = True) -> tuple[str, list[str]]:
    c = container(client)
    with c.db.transaction() as conn:
        project = repo.create_project(conn, "朝の公園")
        if with_character:
            ref = c.paths.characters_dir / "akari" / "refs" / "a.wav"
            ref.parent.mkdir(parents=True, exist_ok=True)
            ref.write_bytes(b"RIFF")
            char = repo.create_character(conn, "akari", "あかり", voice_mode="reference")
            set_id = repo.add_ref_set(conn, char["id"], "ふだん用", is_default=True)
            repo.add_ref_clip(conn, set_id, "characters/akari/refs/a.wav", "sha-a")
        ids = []
        for i, values in enumerate(lines, start=1):
            values = {"source_id_text": str(i), "order_value": i * 10, "speaker": "あかり", "text": f"セリフ{i}", **values}
            ids.append(repo.create_line(conn, project["id"], **values)["id"])
    return project["id"], ids


def wait_idle(client: TestClient, timeout: float = 30) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status = client.get("/api/v1/generation/status").json()
        if status["jobs"]["queued"] == 0 and status["jobs"]["running"] == 0 and status["current"] is None:
            return status
        time.sleep(0.05)
    raise AssertionError(f"queue did not finish: {status}")


def takes_of(client: TestClient, line_id: str) -> list[dict[str, Any]]:
    with container(client).db.readonly() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM takes WHERE line_id = ? ORDER BY take_no", (line_id,))]


def jobs_of(client: TestClient) -> list[dict[str, Any]]:
    with container(client).db.readonly() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM generation_jobs ORDER BY queue_order")]


@pytest.mark.parametrize("kind", ["line", "trial"])
@pytest.mark.parametrize("point", ["selected", "prepared"])
@pytest.mark.parametrize("cancel_all", [False, True])
def test_cancel_before_local_inference(make_client, monkeypatch, kind, point, cancel_all) -> None:
    client = make_client()
    project, (line,) = setup_project(client, [{}])
    gen = container(client).generation
    selected = threading.Event()
    proceed = threading.Event()
    finished = threading.Event()
    calls = []
    run_job = gen._run_job
    publish = gen._publish_status
    runner = gen.runners["local"]
    run = runner.run

    def gate() -> None:
        selected.set()
        assert proceed.wait(10)

    def gated_run_job(job):
        try:
            if point == "selected":
                gate()
            run_job(job)
        finally:
            finished.set()

    def gated_publish(*, force=False):
        if point == "prepared" and threading.current_thread().name == "generation":
            if gen._current and gen._current["stage"] == "generating":
                gate()
        publish(force=force)

    def track_call(*args, **kwargs):
        calls.append(args[0]["job_id"])
        return run(*args, **kwargs)

    monkeypatch.setattr(gen, "_run_job", gated_run_job)
    monkeypatch.setattr(gen, "_publish_status", gated_publish)
    monkeypatch.setattr(runner, "run", track_call)
    try:
        if kind == "trial":
            response = client.post("/api/v1/trials", json={"speaker": "あかり", "text": "試し", "count": 1})
            job_id = response.json()["job_id"]
        else:
            response = client.post("/api/v1/generation/jobs", json={"project_id": project, "line_ids": [line], "count": 1})
            job_id = response.json()["job_ids"][0]
        assert selected.wait(10)
        canceled = client.post("/api/v1/generation/cancel") if cancel_all else client.delete(f"/api/v1/generation/jobs/{job_id}")
        assert canceled.status_code == 200
    finally:
        proceed.set()
    assert finished.wait(15)
    assert [(j["status"], j["done_count"]) for j in jobs_of(client)] == [("canceled", 0)]
    assert calls == []
    assert not list(gen.paths.projects_dir.rglob("*.wav")) and not list(gen.paths.trials_dir.glob("*.wav"))
    assert takes_of(client, line) == []
    assert client.get("/api/v1/trials").json()["trials"] == []


def test_generates_takes_in_script_order_with_seeds_and_files(make_client) -> None:
    client = make_client()
    project_id, (l1, l2) = setup_project(client, [{"seed": 1234}, {}])
    r = client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [l2, l1], "count": 6})
    assert r.status_code == 200 and len(r.json()["job_ids"]) == 2
    status = wait_idle(client)
    assert status["takes"] == {"done": 12, "total": 12} and status["lines"] == {"done": 2, "total": 2}
    assert [j["line_id"] for j in jobs_of(client)] == [l1, l2]  # script order, not request order
    takes = takes_of(client, l1)
    assert [t["take_no"] for t in takes] == [1, 2, 3, 4, 5, 6]
    assert [t["seed"] for t in takes] == [1234 + i * 100000 for i in range(6)]  # the seed column, first run
    assert {t["base_seed"] for t in takes} == {1234} and [t["candidate_index"] for t in takes] == list(range(6))
    data_dir = container(client).paths.data_dir
    for take in takes:
        assert (data_dir / take["file_rel_path"]).is_file()
        assert take["file_rel_path"].startswith("projects/朝の公園/takes/")
    assert takes[0]["file_rel_path"].endswith("_p001_0001_take001_akari_セリフ1.wav")
    conditions = loads_json(takes[0]["conditions_json"], {})
    assert conditions["request"]["ref_wav"].endswith("a.wav") and conditions["voice"]["ref_set"] == "ふだん用"
    assert conditions["num_candidates_in_call"] == 4  # 6 = 4 + 2
    # The second run continues the numbers and does not reuse the seed column (D-3).
    client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [l1], "count": 2})
    wait_idle(client)
    more = takes_of(client, l1)[6:]
    assert [t["take_no"] for t in more] == [7, 8] and more[0]["base_seed"] != 1234
    audio = client.get(f"/api/v1/takes/{takes[0]['id']}/audio")
    assert audio.status_code == 200 and audio.content[:4] == b"RIFF"


def test_same_seed_regeneration_uses_the_recorded_seed(make_client) -> None:
    client = make_client()
    project_id, (l1,) = setup_project(client, [{}])
    client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [l1], "count": 3})
    wait_idle(client)
    third = takes_of(client, l1)[2]
    client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [l1], "count": 1, "base_seed": third["seed"]})
    wait_idle(client)
    again = takes_of(client, l1)[3]
    assert again["seed"] == third["seed"] and again["take_no"] == 4


def test_out_of_memory_halves_the_chunk_and_continues(make_client) -> None:
    client = make_client({"FAKE_WORKER_OOM_ABOVE": "1"})
    project_id, (l1,) = setup_project(client, [{"seed": 5}])
    client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [l1], "count": 3})
    status = wait_idle(client)
    assert [t["seed"] for t in takes_of(client, l1)] == [5, 100005, 200005]  # same seeds however it was split
    assert status["engine"]["chunk_size"] == 1


def test_line_errors_fail_only_that_line(make_client) -> None:
    client = make_client()
    project_id, (bad_set, too_long, empty, ok) = setup_project(
        client, [{"ref_set_name": "ない"}, {"text": "TOOLONG"}, {"text": " "}, {}]
    )
    client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [bad_set, too_long, empty, ok], "count": 1})
    wait_idle(client)
    jobs = {j["line_id"]: j for j in jobs_of(client)}
    assert jobs[bad_set]["error_code"] == "ref_set_not_found"
    assert jobs[too_long]["error_code"] == "token_limit"
    assert jobs[empty]["error_code"] == "empty_text"
    assert jobs[ok]["status"] == "done"
    assert takes_of(client, bad_set) == []


def test_pdd_local_only_switching_queue_retry_and_history(make_client) -> None:
    client = make_client()
    project, (line,) = setup_project(client, [{}])
    payload = {"project_id": project, "line_ids": [line], "count": 6, "base_seed": 61}
    api = "/api/v1/"
    settings = api + "settings"
    jobs = api + "generation/jobs"
    assert client.get(settings).json()["model_kind"] == "normal"
    client.post(jobs, json={**payload, "count": 1}).raise_for_status()
    wait_idle(client)
    engine = container(client).generation.runners["local"].engine
    original = engine._client
    client.patch(settings, json={"model_kind": "pdd4", "model_pdd4_path": "fixture.safetensors"}).raise_for_status()
    assert not original.alive and engine.snapshot()["state"] == "stopped"
    for origin in ("CLI", "MCP"):
        response = client.post(jobs, json=payload, headers={"X-GochamazeVox-Client": origin})
        assert response.json()["error"]["code"] == "pdd4_local_only"
    assert client.post(jobs, json={**payload, "location": "colab"}).status_code == 409
    assert client.patch(settings, json={"generation_location": "colab"}).status_code == 409
    assert client.post(api + "generation/tasks/export", json=payload).status_code == 409
    assert client.post(api + "generation/tasks/import", json={"path": "ignored"}).status_code == 409
    assert len(jobs_of(client)) == 1
    client.post(api + "generation/pause").raise_for_status()
    jid = client.post(jobs, json=payload).json()["job_ids"][0]
    for change in ({"model_kind": "normal"}, {"pdd4_python": "new"}, {"model_pdd4_path": "new"}):
        assert client.patch(settings, json=change).json()["error"]["code"] == "model_settings_busy"
    client.post(api + "generation/cancel").raise_for_status()
    client.post(jobs + "/" + jid + "/retry").raise_for_status()
    client.post(api + "generation/resume").raise_for_status()
    wait_idle(client)
    assert not original.alive
    distilled = engine._client
    rows = takes_of(client, line)
    assert [row["seed"] for row in rows[1:]] == [61 + i * 100000 for i in range(6)]
    for row in rows[1:]:
        cond = loads_json(row["conditions_json"], {})
        assert cond["model"]["kind"] == "pdd4" and cond["model"]["num_steps"] == 4
        assert not any(k.startswith("cfg_") for k in cond["request"])
    client.patch(settings, json={"model_kind": "normal"}).raise_for_status()
    client.post(jobs, json={**payload, "count": 1}).raise_for_status()
    wait_idle(client)
    assert not distilled.alive
    latest = loads_json(takes_of(client, line)[-1]["conditions_json"], {})
    assert latest["model"]["kind"] == "normal" and latest["request"]["cfg_scale_style"] == 5


def test_worker_crash_fails_the_job_and_the_next_job_restarts_it(make_client) -> None:
    client = make_client()
    project_id, (crash, ok) = setup_project(client, [{"text": "CRASH"}, {}])
    client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [crash, ok], "count": 1})
    wait_idle(client)
    jobs = {j["line_id"]: j for j in jobs_of(client)}
    assert jobs[crash]["status"] == "failed" and jobs[crash]["error_code"] == "worker_crashed"
    assert jobs[ok]["status"] == "done" and len(takes_of(client, ok)) == 1
    # A failed job can be retried.
    r = client.post(f"/api/v1/generation/jobs/{jobs[crash]['id']}/retry")
    assert r.status_code == 200


def test_cancel_stops_the_current_take_and_clears_the_queue(make_client, monkeypatch) -> None:
    client = make_client()
    project_id, lines = setup_project(client, [{}, {}, {}])
    runner = container(client).generation.runners["local"]
    started, stop_signal = threading.Event(), threading.Event()
    calls: list[str] = []
    signals: list[str] = []

    def run(task, settings, folder, *, canceled):
        calls.append(task["job_id"])
        started.set()
        assert stop_signal.wait(10)
        assert canceled()
        raise WorkerReplyError("CANCELED")

    def cancel(job_id):
        signals.append(job_id)
        stop_signal.set()

    monkeypatch.setattr(runner, "run", run)
    monkeypatch.setattr(runner, "cancel", cancel)
    try:
        response = client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": lines, "count": 1})
        first = response.json()["job_ids"][0]
        assert started.wait(10)
        assert client.post("/api/v1/generation/cancel").status_code == 200
    finally:
        stop_signal.set()
    wait_idle(client)
    assert calls == signals == [first]
    assert {j["status"] for j in jobs_of(client)} == {"canceled"}
    assert all(takes_of(client, line_id) == [] for line_id in lines)


def test_pause_after_the_current_call_and_resume(make_client, monkeypatch) -> None:
    client = make_client()
    project_id, (l1, l2) = setup_project(client, [{}, {}])
    gen = container(client).generation
    runner = gen.runners["local"]
    run = runner.run
    park = gen._park
    entered, proceed, parked = threading.Event(), threading.Event(), threading.Event()

    def gated_run(*args, **kwargs):
        if not entered.is_set():
            entered.set()
            assert proceed.wait(10)
        return run(*args, **kwargs)

    def observe_park(*args):
        park(*args)
        parked.set()

    monkeypatch.setattr(runner, "run", gated_run)
    monkeypatch.setattr(gen, "_park", observe_park)
    try:
        client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [l1, l2], "count": 6})
        assert entered.wait(10)
        assert client.post("/api/v1/generation/pause").json()["paused"]
    finally:
        proceed.set()
    assert parked.wait(10)
    assert [j["status"] for j in jobs_of(client)] == ["paused", "queued"]
    original = takes_of(client, l1)
    assert len(original) == 4 and takes_of(client, l2) == []
    client.post("/api/v1/generation/resume")
    wait_idle(client)
    assert len(takes_of(client, l1)) == 6 and len(takes_of(client, l2)) == 6
    assert takes_of(client, l1)[:4] == original


def _snapshot(folder: Path) -> dict[Path, tuple[int, str]]:
    return {p: (p.stat().st_size, hashlib.sha256(p.read_bytes()).hexdigest()) for p in folder.iterdir() if p.is_file()}


def _check_files(client, rows, fmt, extra):
    data = container(client).paths.data_dir
    tracked = {data / row["file_rel_path"] for row in rows}
    files = _snapshot(next(iter(tracked)).parent)
    assert len(tracked) == len(rows) and tracked <= files.keys()
    assert all(p.suffix == "." + fmt for p in files)
    assert len(files) == len(rows) + extra
    result = client.get("/api/v1/diagnostics/integrity").raise_for_status().json()
    assert result["ok"] and result["missing_takes"] == 0
    assert result["unknown_files"] == extra
    assert result["unknown_bytes"] == sum(files[p][0] for p in files.keys() - tracked)
    return files


@pytest.mark.parametrize("fmt", ["wav", "mp3"])
@pytest.mark.parametrize("retry", ["none", "after", "immediate"])
def test_cancel_late_local_result_and_retry_only_the_unfinished_takes(make_client, monkeypatch, fmt, retry) -> None:
    client = make_client()
    project, (line,) = setup_project(client, [{"seed": 5}])
    client.patch("/api/v1/settings", json={"take_audio_format": fmt}).raise_for_status()
    c = container(client)
    gen = c.generation
    ready, proceed = threading.Event(), threading.Event()
    registered = []
    publish = gen.bus.publish
    original_store = take_files.store_local_takes

    def observe(event):
        if event["type"] == "take":
            registered.append(event["take_id"])
        publish(event)

    def before_registration(*args, **kwargs):
        if retry != "none" and len(registered) == 4 and not ready.is_set():
            ready.set()
            assert proceed.wait(10)
        return original_store(*args, **kwargs)

    monkeypatch.setattr(gen.bus, "publish", observe)
    monkeypatch.setattr(take_files, "store_local_takes", before_registration)
    with use_codec_for_tests(FakeMp3Codec()):
        try:
            response = client.post("/api/v1/generation/jobs", json={"project_id": project, "line_ids": [line], "count": 6})
            job_id = response.raise_for_status().json()["job_ids"][0]
            if retry != "none":
                assert ready.wait(10)
                original = takes_of(client, line)
                assert len(original) == 4
                before = _check_files(client, original, fmt, 2)
                client.delete(f"/api/v1/generation/jobs/{job_id}").raise_for_status()
                if retry == "after":
                    proceed.set()
                    wait_idle(client)
                    assert _check_files(client, original, fmt, 2) == before
                job = jobs_of(client)[0]
                assert (job["status"], job["done_count"]) == ("canceled", 4)
                client.post(f"/api/v1/generation/jobs/{job_id}/retry").raise_for_status()
        finally:
            proceed.set()
        wait_idle(client)
    assert [(j["status"], j["done_count"]) for j in jobs_of(client)] == [("done", 6)]
    final = takes_of(client, line)
    assert [take["seed"] for take in final] == [5 + i * 100000 for i in range(6)]
    assert registered == [row["id"] for row in final]
    files = _check_files(client, final, fmt, 0 if retry == "none" else 2)
    if retry != "none":
        assert final[:4] == original
        assert before.items() <= files.items()
        assert files.keys() - before.keys() == {c.paths.data_dir / row["file_rel_path"] for row in final[4:]}


@pytest.mark.parametrize("kind", ["line", "trial"])
def test_mp3_does_not_remove_existing_raw_file(make_client, monkeypatch, kind):
    client = make_client()
    project, (line,) = setup_project(client, [{}])
    client.patch("/api/v1/settings", json={"take_audio_format": "mp3"}).raise_for_status()
    gen = container(client).generation
    old = []
    planned = threading.Event()
    build = generation_prepare.build_task

    def prepare_collision(**kwargs):
        task = build(**kwargs)
        folder = gen.paths.trials_dir if kind == "trial" else gen.paths.projects_dir / "朝の公園" / "takes"
        path = folder / kwargs["out_names"][0]
        assert not path.exists()
        path.write_bytes(b"previous work")
        old.append(path)
        planned.set()
        return task

    monkeypatch.setattr(generation_prepare, "build_task", prepare_collision)
    with use_codec_for_tests(FakeMp3Codec()):
        if kind == "trial":
            client.post("/api/v1/trials", json={"speaker": "あかり", "text": "試し", "count": 1}).raise_for_status()
        else:
            gen.enqueue(project, [line], 1)
        assert planned.wait(10)  # queued trials are intentionally omitted from line progress
        wait_idle(client)
    assert len(old) == 1 and old[0].read_bytes() == b"previous work"
    assert jobs_of(client)[0]["status"] == "done"
    assert not list(old[0].parent.glob(".gv-*"))


def test_rollback_does_not_publish_unregistered_takes(make_client, monkeypatch):
    client = make_client()
    project, (line,) = setup_project(client, [{}])
    c = container(client)
    events = []
    monkeypatch.setattr(c.generation.bus, "publish", events.append)
    with c.db.transaction() as conn:
        conn.execute("CREATE TRIGGER fail_progress BEFORE UPDATE OF done_count ON generation_jobs "
                     "BEGIN SELECT RAISE(ABORT, 'rollback test'); END")
    c.generation.enqueue(project, [line], 2)
    wait_idle(client)
    assert takes_of(client, line) == []
    assert jobs_of(client)[0]["done_count"] == 0 and jobs_of(client)[0]["status"] == "failed"
    assert not [e for e in events if e["type"] == "take"]
    assert client.get("/api/v1/diagnostics/integrity").json()["unknown_files"] == 2
    with c.db.transaction() as conn:
        conn.execute("DROP TRIGGER fail_progress")
    c.generation.enqueue(project, [line], 1)
    wait_idle(client)
    _check_files(client, takes_of(client, line), "wav", 2)


def test_cancel_before_worker_returns_late_result_and_retry_only_the_unfinished_takes(make_client, monkeypatch) -> None:
    client = make_client()
    project, (line,) = setup_project(client, [{"seed": 5}])
    runner = container(client).generation.runners["local"]
    run = runner.run
    result_ready, proceed = threading.Event(), threading.Event()

    def delay_last_result(task, *args, **kwargs):
        result = run(task, *args, **kwargs)
        if task["first_index"] and not result_ready.is_set():
            result_ready.set()
            assert proceed.wait(10)
        return result

    monkeypatch.setattr(runner, "run", delay_last_result)
    try:
        response = client.post("/api/v1/generation/jobs", json={"project_id": project, "line_ids": [line], "count": 6})
        job_id = response.json()["job_ids"][0]
        assert result_ready.wait(10)
        original = takes_of(client, line)
        assert len(original) == 4
        assert client.delete(f"/api/v1/generation/jobs/{job_id}").status_code == 200
        assert jobs_of(client)[0]["status"] == "canceled"
        assert client.post(f"/api/v1/generation/jobs/{job_id}/retry").status_code == 200
    finally:
        proceed.set()
    wait_idle(client)
    assert [(j["status"], j["done_count"]) for j in jobs_of(client)] == [("done", 6)]
    final = takes_of(client, line)
    assert final[:4] == original
    assert [take["seed"] for take in final] == [5 + i * 100000 for i in range(6)]


def test_cancel_just_before_worker_command_after_loading(make_client, monkeypatch) -> None:
    client = make_client()
    project, (line,) = setup_project(client, [{}])
    engine = container(client).generation.engine
    ensure_loaded = engine.ensure_loaded
    loaded, proceed = threading.Event(), threading.Event()
    commands = []

    def gate_after_load(settings):
        worker = ensure_loaded(settings)
        write = worker._write

        def track_command(message):
            commands.append(message["cmd"])
            write(message)

        monkeypatch.setattr(worker, "_write", track_command)
        loaded.set()
        assert proceed.wait(10)
        return worker

    monkeypatch.setattr(engine, "ensure_loaded", gate_after_load)
    try:
        client.post("/api/v1/generation/jobs", json={"project_id": project, "line_ids": [line], "count": 1})
        assert loaded.wait(10)
        assert client.post("/api/v1/generation/cancel").status_code == 200
    finally:
        proceed.set()
    wait_idle(client)
    assert "generate" not in commands
    assert jobs_of(client)[0]["status"] == "canceled" and not takes_of(client, line)


def test_interrupted_jobs_wait_after_a_restart(make_client, tmp_path: Path) -> None:
    data_dir = tmp_path / "restart"
    client = make_client(data_dir=data_dir)
    project_id, (l1,) = setup_project(client, [{}])
    client.post("/api/v1/generation/pause")
    client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [l1], "count": 2})
    with container(client).db.transaction() as conn:
        conn.execute("UPDATE generation_jobs SET status = 'running'")  # as if the app was closed mid-job
    client.__exit__(None, None, None)
    client2 = make_client(data_dir=data_dir)
    status = client2.get("/api/v1/generation/status").json()
    assert status["paused"] and status["interrupted"] and status["jobs"]["paused"] == 1
    client2.post("/api/v1/generation/resume")
    wait_idle(client2)
    assert len(takes_of(client2, l1)) == 2


def test_more_than_fifty_needs_confirmation(make_client) -> None:
    client = make_client()
    project_id, (l1,) = setup_project(client, [{}])
    r = client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [l1], "count": 51})
    assert r.status_code == 409 and r.json()["error"] == {"code": "too_many_takes", "params": {"limit": 50}}
    client.post("/api/v1/generation/pause")
    r = client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [l1], "count": 51, "confirm_over_limit": True})
    assert r.status_code == 200
    job_id = r.json()["job_ids"][0]
    assert client.delete(f"/api/v1/generation/jobs/{job_id}").status_code == 200  # cancel a waiting job


def test_lines_marked_skip_are_not_queued(make_client) -> None:
    client = make_client()
    project_id, (skip, ok) = setup_project(client, [{"generate": 0}, {}])
    r = client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [skip, ok], "count": 1})
    assert r.json()["skipped_line_ids"] == [skip] and len(r.json()["job_ids"]) == 1


def test_engine_not_configured(tmp_path: Path) -> None:
    app = create_app(tmp_path / "d", dist_dir=tmp_path / "x")  # the real v5 command, but no folder set
    with TestClient(app, base_url="http://127.0.0.1:8766") as client:
        project_id, (l1,) = setup_project(client, [{}])
        client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [l1], "count": 1})
        wait_idle(client)
        assert jobs_of(client)[0]["error_code"] == "engine_not_configured"


def test_env_check_reads_files_only(client: TestClient, tmp_path: Path) -> None:
    v5 = tmp_path / "Irodori-TTS-v5"
    (v5 / "irodori_tts").mkdir(parents=True)
    (v5 / ".git" / "refs" / "heads").mkdir(parents=True)
    (v5 / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    (v5 / ".git" / "refs" / "heads" / "main").write_text("8761685dfca6fa5fd56a4f1db0316f8254a4ee6a\n")
    model = tmp_path / "models" / "v5" / "model.safetensors"
    (model.parent / "tokenizer").mkdir(parents=True)
    (model.parent / "tokenizer" / "tokenizer_config.json").write_text("{}")
    model.write_bytes(b"x")
    client.patch("/api/v1/settings", json={"itts_v5_dir": str(v5), "model_normal_path": str(model)})
    result = client.get("/api/v1/env/check").json()
    items = {i["key"]: i for i in result["items"]}
    assert items["itts_v5_dir"]["ok"] and items["itts_v5_commit"]["ok"]
    assert not items["itts_v5_python"]["ok"] and items["itts_v5_python"]["hint"] == "setup_v5_python"
    assert items["model_normal"]["ok"] and items["tokenizer_normal"]["ok"]
    assert result["ok"] is False


def test_gui_jobs_can_retry_and_rejects_preview_changed_retry(make_client) -> None:
    client = make_client()
    project_id, (line_id,) = setup_project(client, [{"text": "元の文"}])
    client.post("/api/v1/generation/pause").raise_for_status()
    preview = client.post(
        "/api/v1/generation/preview",
        json={"project_id": project_id, "line_ids": [line_id], "count": 2, "mode": "total"},
    ).json()
    job_id = client.post(
        "/api/v1/generation/jobs",
        json={
            "project_id": project_id,
            "line_ids": [line_id],
            "count": 2,
            "mode": "total",
            "request_id": "gui-check",
            "preview_token": preview["preview_token"],
        },
    ).json()["job_ids"][0]
    client.patch(f"/api/v1/lines/{line_id}", json={"text": "変更後の文"}).raise_for_status()
    client.post("/api/v1/generation/resume").raise_for_status()
    wait_idle(client)

    jobs = client.get("/api/v1/generation/jobs").json()
    failed = next(j for j in jobs if j["id"] == job_id)
    assert failed["status"] == "failed" and failed["error_code"] == "preview_changed"
    assert failed["can_retry"] is False

    retry_resp = client.post(f"/api/v1/generation/jobs/{job_id}/retry")
    assert retry_resp.status_code == 409
    assert retry_resp.json()["error"]["code"] == "preview_changed"

    # Even if the text is reverted back, the invalidated preview_changed job must stay unretryable.
    client.patch(f"/api/v1/lines/{line_id}", json={"text": "元の文"}).raise_for_status()
    assert client.post(f"/api/v1/generation/jobs/{job_id}/retry").status_code == 409
    assert takes_of(client, line_id) == []
