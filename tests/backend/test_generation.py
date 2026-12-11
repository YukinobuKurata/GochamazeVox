from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.db.database import loads_json
from app.engine.engine import fake_worker_command
from app.main import create_app
from app.services import repo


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


def test_cancel_stops_the_current_take_and_clears_the_queue(make_client) -> None:
    client = make_client({"FAKE_WORKER_STEP_DELAY": "0.2"})
    project_id, lines = setup_project(client, [{}, {}, {}])
    client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": lines, "count": 1})
    deadline = time.monotonic() + 10
    while client.get("/api/v1/generation/status").json()["current"] is None and time.monotonic() < deadline:
        time.sleep(0.05)
    client.post("/api/v1/generation/cancel")
    wait_idle(client)
    assert {j["status"] for j in jobs_of(client)} == {"canceled"}
    assert all(takes_of(client, line_id) == [] for line_id in lines)


def test_pause_after_the_current_call_and_resume(make_client) -> None:
    client = make_client({"FAKE_WORKER_STEP_DELAY": "0.05"})
    project_id, (l1, l2) = setup_project(client, [{}, {}])
    client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [l1, l2], "count": 6})
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:  # wait until the first call is sampling
        current = client.get("/api/v1/generation/status").json()["current"]
        if current and current.get("step"):
            break
        time.sleep(0.02)
    client.post("/api/v1/generation/pause")
    time.sleep(1.5)
    status = client.get("/api/v1/generation/status").json()
    assert status["paused"] and status["current"] is None
    assert len(takes_of(client, l1)) == 4 and takes_of(client, l2) == []  # the first call of 4 finished
    client.post("/api/v1/generation/resume")
    wait_idle(client)
    assert len(takes_of(client, l1)) == 6 and len(takes_of(client, l2)) == 6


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
