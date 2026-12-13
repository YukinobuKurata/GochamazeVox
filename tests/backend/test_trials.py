"""Stage 5a K-1: trial voices and dictionary try-reads through the generation queue."""
from __future__ import annotations

import struct
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_generation import container, make_client, setup_project  # noqa: F401 - fixture

from app.db.database import loads_json


@pytest.fixture
def c(make_client):  # noqa: F811
    return make_client()


def wait_trial(client: TestClient, job_id: str, timeout: float = 30) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with container(client).db.readonly() as conn:
            row = conn.execute("SELECT status, error_code FROM generation_jobs WHERE id = ?", (job_id,)).fetchone()
        if row["status"] in ("done", "failed", "canceled"):
            return dict(row)
        time.sleep(0.05)
    raise AssertionError("trial did not finish")


def test_trial_uses_the_speaker_and_a_dictionary_and_lands_in_trials(c: TestClient) -> None:
    setup_project(c, [])
    speaker = c.get("/api/v1/characters").json()[0]
    dictionary = c.post("/api/v1/dictionaries", json={"name": "試し用"}).json()
    c.post(f"/api/v1/dictionaries/{dictionary['id']}/entries", json={"surface": "辛い", "reading": "つらい"})
    job = c.post("/api/v1/trials", json={
        "kind": "try_read", "character_id": speaker["id"], "text": "今日は辛い日[sigh]", "count": 2,
        "dictionary_id": dictionary["id"],
    }).json()
    assert wait_trial(c, job["job_id"])["status"] == "done"
    listed = c.get("/api/v1/trials", params={"dictionary_id": dictionary["id"]}).json()["trials"]
    assert len(listed) == 2
    assert {t["sent_text"] for t in listed} == {"今日はつらい日[sigh]"}
    assert listed[0]["kind"] == "try_read" and listed[0]["character_id"] == speaker["id"]
    paths = container(c).paths
    with container(c).db.readonly() as conn:
        rels = [r["file_rel_path"] for r in conn.execute("SELECT file_rel_path FROM trials")]
        takes = conn.execute("SELECT COUNT(*) FROM takes").fetchone()[0]
    assert takes == 0
    assert all((paths.data_dir / rel).is_file() and (paths.data_dir / rel).parent == paths.trials_dir for rel in rels)
    assert c.get(f"/api/v1/trials/{listed[0]['id']}/audio").status_code == 200
    assert c.delete(f"/api/v1/trials/{listed[0]['id']}").status_code == 200
    assert not (paths.data_dir / rels[0]).exists() or not (paths.data_dir / rels[1]).exists()
    assert c.delete("/api/v1/trials").json() == {"deleted": 1}


def test_unregistered_voice_with_a_voice_caption_and_a_missing_reference_group(c: TestClient) -> None:
    ok = c.post("/api/v1/trials", json={"speaker": "通りすがり", "text": "おはよう", "voice_caption": "低い声"}).json()
    assert wait_trial(c, ok["job_id"])["status"] == "done"
    trial = c.get("/api/v1/trials").json()["trials"][0]
    with container(c).db.readonly() as conn:
        conditions = loads_json(conn.execute("SELECT conditions_json FROM trials WHERE id = ?", (trial["id"],)).fetchone()[0], {})
    assert conditions["voice"]["mode"] == "voice_caption"
    setup_project(c, [])
    speaker = c.get("/api/v1/characters").json()[0]
    bad = c.post("/api/v1/trials", json={"character_id": speaker["id"], "text": "おはよう", "ref_set_name": "泣き用"}).json()
    done = wait_trial(c, bad["job_id"])
    assert done == {"status": "failed", "error_code": "ref_set_not_found"}
    assert c.get("/api/v1/trials").json()["jobs"][0]["error_code"] == "ref_set_not_found"
    assert c.delete(f"/api/v1/trials/jobs/{bad['job_id']}").status_code == 200
    assert c.get("/api/v1/trials").json()["jobs"] == []
    assert c.delete(f"/api/v1/trials/jobs/{bad['job_id']}").status_code == 404
    again = c.post("/api/v1/trials", json={"character_id": speaker["id"], "text": "x", "ref_set_name": "泣き用"}).json()
    wait_trial(c, again["job_id"])
    c.delete("/api/v1/trials", params={"character_id": "someone-else"})
    assert len(c.get("/api/v1/trials").json()["jobs"]) == 1
    c.delete("/api/v1/trials", params={"character_id": speaker["id"]})
    assert c.get("/api/v1/trials").json()["jobs"] == []
    assert c.post("/api/v1/trials", json={"character_id": "nope", "text": "x"}).status_code == 404
    assert c.post("/api/v1/trials", json={"text": "x", "count": 5}).status_code == 422


def test_trials_go_ahead_of_waiting_lines_and_stay_out_of_line_progress(c: TestClient) -> None:
    project_id, (l1, l2) = setup_project(c, [{}, {}])
    c.post("/api/v1/generation/pause")
    c.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [l1, l2], "count": 1})
    job = c.post("/api/v1/trials", json={"speaker": "あかり", "text": "試し"}).json()
    with container(c).db.readonly() as conn:
        order = [r["kind"] for r in conn.execute("SELECT kind FROM generation_jobs WHERE status = 'queued' ORDER BY queue_order")]
    assert order == ["trial", "line", "line"]
    status = c.get("/api/v1/generation/status").json()
    assert status["lines"]["total"] == 2 and status["jobs"]["queued"] == 2
    assert all(j["kind"] == "line" for j in c.get("/api/v1/generation/jobs").json())
    c.post("/api/v1/generation/resume")
    assert wait_trial(c, job["job_id"])["status"] == "done"


def _wav(path: Path, seconds: float = 0.5, rate: int = 24000) -> Path:
    frames = int(seconds * rate)
    data = b"\x00\x00" * frames
    path.write_bytes(
        b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
        + b"data" + struct.pack("<I", len(data)) + data
    )
    return path


def test_a_batch_runner_result_for_a_trial_is_stored_as_a_trial(c: TestClient, tmp_path: Path) -> None:
    # The Colab runner hands each finished file to TaskExchange.register; a trial task must not become a take.
    setup_project(c, [])
    c.post("/api/v1/generation/pause")
    job_id = c.post("/api/v1/trials", json={"speaker": "あかり", "text": "おはよう"}).json()["job_id"]
    gen = container(c).generation
    with container(c).db.transaction() as conn:
        conn.execute("UPDATE generation_jobs SET status = 'running' WHERE id = ?", (job_id,))
        job = dict(conn.execute("SELECT * FROM generation_jobs WHERE id = ?", (job_id,)).fetchone())
    settings = container(c).settings.get_all()
    prepared = gen._prepare_trial(job, settings)  # noqa: SLF001
    task = prepared.task(job, gen.paths.data_dir, settings["model_kind"], first_index=0, count=1)
    take = {"index": 0, "seed": task["base_seed"], "file": "x.wav"}
    ids = container(c).exchange.register(
        task, [(take, _wav(tmp_path / "x.wav"), 24000, 0.5)], location="colab", gpu_name="T4", versions={},
        messages=[], settings=settings, job_id=job_id,
    )
    with container(c).db.readonly() as conn:
        row = conn.execute("SELECT * FROM trials WHERE id = ?", (ids[0],)).fetchone()
        assert conn.execute("SELECT COUNT(*) FROM takes").fetchone()[0] == 0
    assert loads_json(row["conditions_json"], {})["location"] == "colab"
    assert (container(c).paths.data_dir / row["file_rel_path"]).is_file()


def test_add_a_trial_voice_or_a_take_to_a_reference_group(c: TestClient) -> None:
    """Stage 5b V-1: the audio is copied into the speaker's folder; the trial and the take stay."""
    project, _ = setup_project(c, [{}])
    speaker = c.get("/api/v1/characters").json()[0]
    url = f"/api/v1/characters/{speaker['id']}/ref-sets/add-voice"
    job = c.post("/api/v1/trials", json={"character_id": speaker["id"], "text": "おはよう", "count": 1}).json()
    assert wait_trial(c, job["job_id"])["status"] == "done"
    trial = c.get("/api/v1/trials").json()["trials"][0]

    added = c.post(url, json={"trial_id": trial["id"], "new_group": "明るい", "use_reference": True})
    assert added.status_code == 200, added.json()
    group = next(g for g in added.json()["ref_sets"] if g["name"] == "明るい")
    assert len(group["clips"]) == 1 and group["clips"][0]["duration_sec"] > 0
    assert added.json()["voice_mode"] == "reference"
    assert c.get(f"/api/v1/trials/{trial['id']}/audio").status_code == 200  # the trial stays
    assert c.post(url, json={"trial_id": trial["id"], "new_group": "明るい"}).json()["error"]["code"] == "character_group_taken"

    # A take, into the existing group.
    paths = container(c).paths
    line = c.get(f"/api/v1/projects/{project}/lines").json()["lines"][0]
    with container(c).db.readonly() as conn:
        rel = conn.execute("SELECT file_rel_path FROM trials WHERE id = ?", (trial["id"],)).fetchone()[0]
    take_file = paths.data_dir / "projects" / "x" / "t001.wav"
    take_file.parent.mkdir(parents=True, exist_ok=True)
    take_file.write_bytes((paths.data_dir / rel).read_bytes())
    with container(c).db.transaction() as conn:
        conn.execute(
            "INSERT INTO takes (id, line_id, take_no, file_rel_path, duration_sec, sample_rate, seed, base_seed, "
            "candidate_index, fingerprint, fingerprint_parts_json, conditions_json, created_at) "
            "VALUES ('take1', ?, 1, 'projects/x/t001.wav', 1.0, 24000, 1, 1, 0, 'fp', '{}', '{}', '2026-12-10T00:00:00Z')",
            (line["id"],),
        )
    again = c.post(url, json={"take_id": "take1", "group_id": group["id"]})
    assert again.status_code == 200
    assert len(next(g for g in again.json()["ref_sets"] if g["id"] == group["id"])["clips"]) == 2
    assert take_file.is_file()

    # Exactly one source and one destination; a missing source is not found.
    assert c.post(url, json={"trial_id": trial["id"], "take_id": "take1", "group_id": group["id"]}).status_code == 422
    assert c.post(url, json={"trial_id": trial["id"]}).status_code == 422
    assert c.post(url, json={"trial_id": "nope", "group_id": group["id"]}).status_code == 404
