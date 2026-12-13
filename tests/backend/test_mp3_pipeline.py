"""D-54 (A-1..A-5): MP3 generation, task import, audio streaming, waveforms, ref clips, and batch WAV->MP3 conversion."""
from __future__ import annotations

import hashlib
import math
import struct
import subprocess
import sys
import time
import wave
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import repo_root
from app.db.database import loads_json
from app.domain.audio_io import (
    AudioCodecError,
    FakeMp3Codec,
    is_mp3_bytes,
    is_wav_bytes,
    use_codec_for_tests,
)
from app.engine.engine import VERIFIED_V5_COMMIT, fake_worker_command
from app.main import create_app
from app.services import repo
from app.services.waveform_service import PEAK_COUNT

FAKE_WORKER = repo_root() / "backend" / "app" / "engine" / "fake_worker.py"


@pytest.fixture
def make_client(tmp_path: Path) -> Iterator[Callable[..., TestClient]]:
    clients: list[TestClient] = []

    def make(data_dir: Path | None = None) -> TestClient:
        app = create_app(
            data_dir or tmp_path / "data",
            dist_dir=tmp_path / "no-dist",
            worker_command=lambda _settings: fake_worker_command(),
        )
        client = TestClient(app, base_url="http://127.0.0.1:8766")
        client.__enter__()
        clients.append(client)
        client.patch("/api/v1/settings", json={"model_normal_path": "Z:/gochamazevox-test-fixtures/model.safetensors"})
        return client

    yield make
    for client in clients:
        client.__exit__(None, None, None)


def _container(client: TestClient) -> Any:
    return client.app.state.container


def _sine_wav(path: Path, *, seconds: float = 0.6, rate: int = 48000, freq: float = 440.0) -> Path:
    total = int(rate * seconds)
    samples = bytearray()
    for i in range(total):
        samples += struct.pack("<h", int(12000 * math.sin(2 * math.pi * freq * i / rate)))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(bytes(samples))
    return path


def _setup_project(client: TestClient, name: str = "朝の公園", line_count: int = 2) -> tuple[str, str, list[str]]:
    c = _container(client)
    with c.db.transaction() as conn:
        project = repo.create_project(conn, name)
        existing_char = conn.execute(
            "SELECT id FROM characters WHERE TRIM(display_name) = 'あかり' AND deleted_at IS NULL"
        ).fetchone()
        if existing_char is None:
            ref = _sine_wav(c.paths.characters_dir / "akari" / "refs" / "a.wav", seconds=0.3)
            assert ref.is_file()
            char = repo.create_character(conn, "akari", "あかり", voice_mode="reference")
            char_id = char["id"]
            set_id = repo.add_ref_set(conn, char_id, "通常", is_default=True)
            repo.add_ref_clip(conn, set_id, "characters/akari/refs/a.wav", "a" * 64)
        else:
            char_id = existing_char["id"]
        line_ids = [
            repo.create_line(
                conn,
                project["id"],
                source_id_text=str(i),
                order_value=i * 10,
                speaker="あかり",
                text=f"テストセリフ{i}",
            )["id"]
            for i in range(1, line_count + 1)
        ]
    return project["id"], char_id, line_ids


def _wait_idle(client: TestClient, timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status = client.get("/api/v1/generation/status").json()
        with _container(client).db.readonly() as conn:
            active_trials = conn.execute(
                "SELECT COUNT(*) FROM generation_jobs WHERE status IN ('queued', 'running')"
            ).fetchone()[0]
        if status["jobs"]["queued"] == 0 and status["jobs"]["running"] == 0 and status["current"] is None and active_trials == 0:
            return
        time.sleep(0.05)
    raise AssertionError("generation queue did not become idle")


def _takes_of(client: TestClient, line_id: str) -> list[dict[str, Any]]:
    with _container(client).db.readonly() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM takes WHERE line_id = ? ORDER BY take_no", (line_id,))]


def test_local_and_trial_mp3_generation_and_no_stale_on_format_switch(make_client: Callable[..., TestClient]) -> None:
    client = make_client()
    project_id, char_id, (line_id, _) = _setup_project(client)
    client.patch("/api/v1/settings", json={"take_audio_format": "mp3", "take_mp3_bitrate_kbps": 128}).raise_for_status()

    with use_codec_for_tests(FakeMp3Codec()):
        r_line = client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [line_id], "count": 2})
        assert r_line.status_code == 200
        r_trial = client.post("/api/v1/trials", json={"character_id": char_id, "text": "試し読みです", "count": 2})
        assert r_trial.status_code == 200
        _wait_idle(client)

    c = _container(client)
    takes = _takes_of(client, line_id)
    assert len(takes) == 2
    for take in takes:
        assert take["file_rel_path"].endswith(".mp3")
        path = c.paths.data_dir / take["file_rel_path"]
        assert path.is_file() and is_mp3_bytes(path.read_bytes()[:16])
        cond = loads_json(take["conditions_json"], {})
        assert cond["audio_format"] == "mp3"
        assert cond["mp3_bitrate_kbps"] == 128

    take_folder = (c.paths.data_dir / takes[0]["file_rel_path"]).parent
    assert not list(take_folder.glob("*.raw.wav"))
    assert not [p for p in take_folder.iterdir() if ".part" in p.name]

    with c.db.readonly() as conn:
        trial_rows = [dict(r) for r in conn.execute("SELECT * FROM trials ORDER BY created_at, rowid")]
    assert len(trial_rows) == 2
    for trial in trial_rows:
        assert trial["file_rel_path"].endswith(".mp3")
        tpath = c.paths.data_dir / trial["file_rel_path"]
        assert tpath.is_file() and is_mp3_bytes(tpath.read_bytes()[:16])
        tcond = loads_json(trial["conditions_json"], {})
        assert tcond["audio_format"] == "mp3"
        assert tcond["mp3_bitrate_kbps"] == 128
    assert not list(c.paths.trials_dir.glob("*.raw.wav"))

    # Switching back to WAV must not mark existing MP3 takes stale, and mixed WAV+MP3 on the same line works.
    client.patch("/api/v1/settings", json={"take_audio_format": "wav"}).raise_for_status()
    line_state = client.get(f"/api/v1/projects/{project_id}/lines").raise_for_status().json()["lines"][0]
    assert line_state["id"] == line_id
    assert line_state["stale"] == []

    client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [line_id], "count": 1}).raise_for_status()
    _wait_idle(client)
    takes_after = _takes_of(client, line_id)
    assert len(takes_after) == 3
    assert takes_after[2]["file_rel_path"].endswith(".wav")
    wav_cond = loads_json(takes_after[2]["conditions_json"], {})
    assert wav_cond["audio_format"] == "wav"
    assert "mp3_bitrate_kbps" not in wav_cond
    assert client.get(f"/api/v1/projects/{project_id}/lines").json()["lines"][0]["stale"] == []


@pytest.mark.parametrize("kind", ["line", "trial"])
def test_mp3_conversion_failure_only_cleans_own_outputs(make_client, kind):
    class FailSecond(FakeMp3Codec):
        calls = 0

        def encode_wav_to_mp3(self, *args):
            self.calls += 1
            super().encode_wav_to_mp3(*args)
            if self.calls == 2:
                raise AudioCodecError("audio_encode_failed", "second take")

    client = make_client()
    pid, char, (line, _) = _setup_project(client)
    c = _container(client)
    client.patch("/api/v1/settings", json={"take_audio_format": "mp3"}).raise_for_status()
    folder = c.paths.trials_dir if kind == "trial" else c.paths.projects_dir / "朝の公園" / "takes"
    folder.mkdir(parents=True, exist_ok=True)
    existing = folder / "prior.mp3"
    existing.write_bytes(b"keep")
    with use_codec_for_tests(FailSecond()):
        if kind == "trial":
            client.post("/api/v1/trials", json={"character_id": char, "text": "試し", "count": 2}).raise_for_status()
        else:
            c.generation.enqueue(pid, [line], 2)
        _wait_idle(client)
    assert list(folder.iterdir()) == [existing] and existing.read_bytes() == b"keep"
    with c.db.readonly() as conn:
        job = conn.execute("SELECT status, error_code, done_count FROM generation_jobs").fetchone()
        assert tuple(job) == ("failed", "audio_encode_failed", 0)
        assert conn.execute("SELECT COUNT(*) FROM trials").fetchone()[0] == 0
    assert not _takes_of(client, line)


def test_missing_ffmpeg_rejects_mp3_enqueue_and_keeps_env_check_ok(
    make_client: Callable[..., TestClient], tmp_path: Path,
) -> None:
    client = make_client()
    project_id, char_id, (line_id, _) = _setup_project(client)
    client.patch("/api/v1/settings", json={"take_audio_format": "mp3"}).raise_for_status()

    # Prepare a valid v5 directory layout so env/check ok == True for the v5 items.
    v5 = tmp_path / "v5"
    (v5 / "irodori_tts").mkdir(parents=True)
    (v5 / ".git" / "refs" / "heads").mkdir(parents=True)
    (v5 / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (v5 / ".git" / "refs" / "heads" / "main").write_text(VERIFIED_V5_COMMIT + "\n", encoding="utf-8")
    py = tmp_path / "python.exe"
    py.write_bytes(b"py")
    model = tmp_path / "models" / "model.safetensors"
    (model.parent / "tokenizer").mkdir(parents=True)
    (model.parent / "tokenizer" / "tokenizer_config.json").write_text("{}", encoding="utf-8")
    model.write_bytes(b"weights")
    client.patch(
        "/api/v1/settings",
        json={"itts_v5_dir": str(v5), "itts_v5_python": str(py), "model_normal_path": str(model)},
    ).raise_for_status()

    with use_codec_for_tests(FakeMp3Codec(available=False)):
        r_job = client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [line_id], "count": 1})
        assert r_job.status_code == 409
        assert r_job.json()["error"]["code"] == "ffmpeg_not_found"

        # Preview remains available without creating jobs.
        r_prev = client.post("/api/v1/generation/preview", json={"project_id": project_id, "line_ids": [line_id], "count": 1})
        assert r_prev.status_code == 200

        r_trial = client.post("/api/v1/trials", json={"character_id": char_id, "text": "試し", "count": 1})
        assert r_trial.status_code == 409
        assert r_trial.json()["error"]["code"] == "ffmpeg_not_found"

        with _container(client).db.readonly() as conn:
            assert conn.execute("SELECT COUNT(*) FROM generation_jobs").fetchone()[0] == 0

        env = client.get("/api/v1/env/check").raise_for_status().json()
        assert env["ffmpeg"] == {"available": False, "path": None}
        assert env["ok"] is True

    # If FFmpeg disappears after enqueueing while paused, the job fails safely with ffmpeg_not_found.
    client.post("/api/v1/generation/pause").raise_for_status()
    with use_codec_for_tests(FakeMp3Codec(available=True)):
        job_id = client.post(
            "/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [line_id], "count": 1},
        ).raise_for_status().json()["job_ids"][0]
        env_ok = client.get("/api/v1/env/check").raise_for_status().json()
        assert env_ok["ffmpeg"]["available"] is True and env_ok["ok"] is True

    with use_codec_for_tests(FakeMp3Codec(available=False)):
        client.post("/api/v1/generation/resume").raise_for_status()
        _wait_idle(client)

    with _container(client).db.readonly() as conn:
        job_row = conn.execute("SELECT status, error_code FROM generation_jobs WHERE id = ?", (job_id,)).fetchone()
    assert job_row["status"] == "failed" and job_row["error_code"] == "ffmpeg_not_found"


def test_external_task_exchange_imports_as_mp3(make_client: Callable[..., TestClient], tmp_path: Path) -> None:
    client = make_client()
    project_id, char_id, (line_id, _) = _setup_project(client)

    exported = client.post(
        "/api/v1/generation/tasks/export",
        json={"project_id": project_id, "line_ids": [line_id], "count": 2},
    ).raise_for_status().json()

    work = tmp_path / "ext"
    pkg_dir = work / "pkg"
    with zipfile.ZipFile(exported["package_path"]) as zf:
        zf.extractall(pkg_dir)
    proc = subprocess.run(
        [
            sys.executable,
            str(pkg_dir / "worker" / "run_tasks.py"),
            "--package", str(pkg_dir),
            "--out", str(work / "results"),
            "--repo", str(FAKE_WORKER.parent),
            "--checkpoint", str(work / "model.safetensors"),
            "--worker", str(FAKE_WORKER),
        ],
        capture_output=True, text=True, encoding="utf-8", timeout=120, check=False,
    )
    assert proc.returncode == 0, proc.stderr

    client.patch("/api/v1/settings", json={"take_audio_format": "mp3", "take_mp3_bitrate_kbps": 192}).raise_for_status()

    originals = {p: hashlib.sha256(p.read_bytes()).digest() for p in (work / "results").rglob("*.wav")}
    assert len(originals) == 2
    with use_codec_for_tests(FakeMp3Codec(available=False)):
        failed_imp = client.post("/api/v1/generation/tasks/import", json={"path": str(work / "results")})
        assert failed_imp.status_code == 409
        assert failed_imp.json()["error"]["code"] == "ffmpeg_not_found"
        assert _takes_of(client, line_id) == []

    with use_codec_for_tests(FakeMp3Codec()):
        report = client.post("/api/v1/generation/tasks/import", json={"path": str(work / "results")}).raise_for_status().json()
    assert report["imported"] == 2 and report["errors"] == []
    c = _container(client)
    takes = _takes_of(client, line_id)
    assert len(takes) == 2
    for take in takes:
        assert take["file_rel_path"].endswith(".mp3")
        path = c.paths.data_dir / take["file_rel_path"]
        assert path.is_file() and is_mp3_bytes(path.read_bytes()[:16])
        cond = loads_json(take["conditions_json"], {})
        assert cond["audio_format"] == "mp3" and cond["mp3_bitrate_kbps"] == 192

        assert cond["line_detail"]["cfg_override"] == {} and cond["imported"]["file"]
    assert all(hashlib.sha256(p.read_bytes()).digest() == digest for p, digest in originals.items())

    # Trial registration through TaskExchange.register (Colab batch path) also encodes to MP3.
    client.post("/api/v1/generation/pause").raise_for_status()
    with use_codec_for_tests(FakeMp3Codec()):
        t_job_id = client.post("/api/v1/trials", json={"character_id": char_id, "text": "外部試し"}).raise_for_status().json()["job_id"]
        with c.db.transaction() as conn:
            conn.execute("UPDATE generation_jobs SET status = 'running' WHERE id = ?", (t_job_id,))
            job = dict(conn.execute("SELECT * FROM generation_jobs WHERE id = ?", (t_job_id,)).fetchone())
        settings = c.settings.get_all()
        prepared = c.generation._prepare_trial(job, settings)  # noqa: SLF001
        task = prepared.task(job, c.generation.paths.data_dir, settings["model_kind"], first_index=0, count=1)
        staged_wav = _sine_wav(tmp_path / "colab_trial.wav", seconds=0.5)
        trial_ids = c.exchange.register(
            task,
            [({"index": 0, "seed": task["base_seed"], "file": "colab_trial.wav"}, staged_wav, 48000, 0.5)],
            location="colab",
            gpu_name="T4",
            versions={},
            messages=[],
            settings=settings,
            job_id=t_job_id,
        )
    with c.db.readonly() as conn:
        trow = conn.execute("SELECT * FROM trials WHERE id = ?", (trial_ids[0],)).fetchone()
    assert trow["file_rel_path"].endswith(".mp3")
    assert is_mp3_bytes((c.paths.data_dir / trow["file_rel_path"]).read_bytes()[:16])
    assert loads_json(trow["conditions_json"], {})["audio_format"] == "mp3"


def test_mp3_audio_streaming_waveform_cache_and_add_voice(make_client: Callable[..., TestClient]) -> None:
    client = make_client()
    project_id, char_id, (line_id, _) = _setup_project(client)
    client.patch("/api/v1/settings", json={"take_audio_format": "mp3", "take_mp3_bitrate_kbps": 192}).raise_for_status()

    with use_codec_for_tests(FakeMp3Codec()):
        client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [line_id], "count": 2}).raise_for_status()
        client.post("/api/v1/trials", json={"character_id": char_id, "text": "参照追加用", "count": 1}).raise_for_status()
        _wait_idle(client)

    c = _container(client)
    t1, t2 = _takes_of(client, line_id)
    trial = client.get("/api/v1/trials").raise_for_status().json()["trials"][0]

    r_take_audio = client.get(f"/api/v1/takes/{t1['id']}/audio")
    assert r_take_audio.status_code == 200
    assert r_take_audio.headers["content-type"].startswith("audio/mpeg")
    assert is_mp3_bytes(r_take_audio.content[:16])

    r_trial_audio = client.get(f"/api/v1/trials/{trial['id']}/audio")
    assert r_trial_audio.status_code == 200
    assert r_trial_audio.headers["content-type"].startswith("audio/mpeg")
    assert is_mp3_bytes(r_trial_audio.content[:16])

    # Uncached MP3 waveform without FFmpeg returns 409 ffmpeg_not_found.
    with use_codec_for_tests(FakeMp3Codec(available=False)):
        no_ff = client.get(f"/api/v1/takes/{t1['id']}/waveform")
        assert no_ff.status_code == 409
        assert no_ff.json()["error"]["code"] == "ffmpeg_not_found"

    with use_codec_for_tests(FakeMp3Codec()):
        wf = client.get(f"/api/v1/takes/{t1['id']}/waveform").raise_for_status().json()
    assert len(wf["peaks"]) == PEAK_COUNT and wf["duration_sec"] > 0 and max(wf["peaks"]) > 0
    cache_file = c.paths.cache_dir / "waveforms" / f"{t1['id']}.json"
    assert cache_file.is_file()

    # Second call hits the waveform disk cache without invoking FFmpeg.
    with use_codec_for_tests(FakeMp3Codec(available=False)):
        wf_cached = client.get(f"/api/v1/takes/{t1['id']}/waveform").raise_for_status().json()
    assert wf_cached == wf

    # Add MP3 trial and MP3 take (including fallback when DB duration_sec <= 0) to reference groups.
    add_url = f"/api/v1/characters/{char_id}/ref-sets/add-voice"
    added_trial = client.post(add_url, json={"trial_id": trial["id"], "new_group": "MP3参照"}).raise_for_status().json()
    mp3_group = next(g for g in added_trial["ref_sets"] if g["name"] == "MP3参照")
    assert len(mp3_group["clips"]) == 1 and mp3_group["clips"][0]["duration_sec"] > 0 and mp3_group["clips"][0]["verified"]

    with c.db.transaction() as conn:
        conn.execute("UPDATE takes SET duration_sec = 0 WHERE id = ?", (t2["id"],))
    with use_codec_for_tests(FakeMp3Codec()):
        added_take = client.post(add_url, json={"take_id": t2["id"], "group_id": mp3_group["id"]}).raise_for_status().json()
    mp3_group_after = next(g for g in added_take["ref_sets"] if g["name"] == "MP3参照")
    assert len(mp3_group_after["clips"]) == 2
    assert all(clip["duration_sec"] > 0 and clip["verified"] for clip in mp3_group_after["clips"])


def test_integrity_detects_stray_mp3_and_accepts_registered_mp3(make_client: Callable[..., TestClient]) -> None:
    client = make_client()
    project_id, _, (line_id, _) = _setup_project(client)
    client.patch("/api/v1/settings", json={"take_audio_format": "mp3"}).raise_for_status()

    with use_codec_for_tests(FakeMp3Codec()):
        client.post("/api/v1/generation/jobs", json={"project_id": project_id, "line_ids": [line_id], "count": 1}).raise_for_status()
        _wait_idle(client)

    c = _container(client)
    take = _takes_of(client, line_id)[0]
    takes_folder = (c.paths.data_dir / take["file_rel_path"]).parent

    # Temporary hidden / .part. / .raw.wav files must be ignored by integrity().
    (takes_folder / ".temp.1234.0.raw.wav").write_bytes(b"temp1")
    (takes_folder / "sample.part.mp3").write_bytes(b"temp2")

    clean = client.get("/api/v1/diagnostics/integrity").raise_for_status().json()
    assert clean["ok"] is True
    assert clean["missing_takes"] == 0
    assert clean["unknown_files"] == 0 and clean["unknown_bytes"] == 0

    stray = takes_folder / "unregistered.mp3"
    stray.write_bytes(b"ID3" + b"x" * 20)
    dirty = client.get("/api/v1/diagnostics/integrity").raise_for_status().json()
    assert dirty["ok"] is True  # stray files do not mark DB links broken, matching existing WAV behavior
    assert dirty["unknown_files"] == 1 and dirty["unknown_bytes"] == 23


def test_batch_convert_wav_takes_to_mp3_preview_and_execute(make_client: Callable[..., TestClient]) -> None:
    client = make_client()
    p1, _, (p1_l1, p1_l2) = _setup_project(client, name="作品1", line_count=2)
    p2, _, (p2_l1,) = _setup_project(client, name="作品2", line_count=1)

    # Generate WAV takes: p1 has 2 takes on l1 (1 adopted, 1 unadopted) + 1 take on l2; p2 has 1 take on l1.
    client.post("/api/v1/generation/jobs", json={"project_id": p1, "line_ids": [p1_l1], "count": 2}).raise_for_status()
    client.post("/api/v1/generation/jobs", json={"project_id": p1, "line_ids": [p1_l2], "count": 1}).raise_for_status()
    client.post("/api/v1/generation/jobs", json={"project_id": p2, "line_ids": [p2_l1], "count": 1}).raise_for_status()
    _wait_idle(client)

    c = _container(client)
    p1_l1_takes = _takes_of(client, p1_l1)
    p1_l2_take = _takes_of(client, p1_l2)[0]
    p2_take = _takes_of(client, p2_l1)[0]
    adopted_take, unadopted_take = p1_l1_takes[0], p1_l1_takes[1]

    # Adopt p1_l1's first take and create a waveform cache entry for the unadopted take.
    client.post(f"/api/v1/lines/{p1_l1}/adopt", json={"take_id": adopted_take["id"]}).raise_for_status()
    client.get(f"/api/v1/takes/{unadopted_take['id']}/waveform").raise_for_status()
    wf_cache = c.paths.cache_dir / "waveforms" / f"{unadopted_take['id']}.json"
    assert wf_cache.is_file()

    # Pre-create a conflicting .mp3 name on disk for p1_l2_take to verify _2.mp3 collision avoidance.
    l2_wav_path = c.paths.data_dir / p1_l2_take["file_rel_path"]
    colliding_mp3 = l2_wav_path.with_suffix(".mp3")
    colliding_mp3.write_bytes(b"ID3existing")

    # Unknown project_id -> 404; active generation -> 409 generation_running.
    assert client.post("/api/v1/diagnostics/convert-mp3/preview", json={"project_id": "no-such-project"}).status_code == 404
    with use_codec_for_tests(FakeMp3Codec()):
        assert client.post("/api/v1/diagnostics/convert-mp3", json={"project_id": "no-such-project"}).status_code == 404
        c.generation._current = {"job_id": "running-job"}  # noqa: SLF001
        try:
            busy = client.post("/api/v1/diagnostics/convert-mp3", json={"project_id": p1})
            assert busy.status_code == 409 and busy.json()["error"]["code"] == "generation_running"
        finally:
            c.generation._current = None  # noqa: SLF001

    # Missing FFmpeg -> preview reports ffmpeg_available=False, convert returns 409 ffmpeg_not_found.
    with use_codec_for_tests(FakeMp3Codec(available=False)):
        prev_noff = client.post(
            "/api/v1/diagnostics/convert-mp3/preview",
            json={"project_id": p1, "keep_adopted_wav": True, "bitrate_kbps": 128},
        ).raise_for_status().json()
        assert prev_noff["ffmpeg_available"] is False
        assert prev_noff["bitrate_kbps"] == 128
        assert prev_noff["wav_count"] == 2
        assert prev_noff["skipped_adopted_count"] == 1
        assert prev_noff["current_bytes"] > prev_noff["estimated_mp3_bytes"] > 0
        assert prev_noff["estimated_saved_bytes"] == prev_noff["current_bytes"] - prev_noff["estimated_mp3_bytes"]

        err_noff = client.post("/api/v1/diagnostics/convert-mp3", json={"project_id": p1})
        assert err_noff.status_code == 409
        assert err_noff.json()["error"]["code"] == "ffmpeg_not_found"

    # Convert p1 only with keep_adopted_wav=True.
    old_unadopted_wav = c.paths.data_dir / unadopted_take["file_rel_path"]
    old_adopted_wav = c.paths.data_dir / adopted_take["file_rel_path"]
    old_p2_wav = c.paths.data_dir / p2_take["file_rel_path"]

    with use_codec_for_tests(FakeMp3Codec()):
        res_p1 = client.post(
            "/api/v1/diagnostics/convert-mp3",
            json={"project_id": p1, "keep_adopted_wav": True, "bitrate_kbps": 128},
        ).raise_for_status().json()

    assert res_p1["converted_count"] == 2
    assert res_p1["skipped_adopted_count"] == 1
    assert res_p1["before_bytes"] > res_p1["after_bytes"] > 0
    assert res_p1["saved_bytes"] == res_p1["before_bytes"] - res_p1["after_bytes"]

    # Adopted WAV in p1 and WAV in p2 are untouched; converted WAVs and old waveform cache are removed.
    assert old_adopted_wav.is_file() and is_wav_bytes(old_adopted_wav.read_bytes()[:16])
    assert old_p2_wav.is_file() and is_wav_bytes(old_p2_wav.read_bytes()[:16])
    assert not old_unadopted_wav.exists()
    assert not l2_wav_path.exists()
    assert not wf_cache.exists()
    assert colliding_mp3.read_bytes() == b"ID3existing"

    updated_l2 = _takes_of(client, p1_l2)[0]
    assert updated_l2["file_rel_path"].endswith("_2.mp3")
    assert is_mp3_bytes((c.paths.data_dir / updated_l2["file_rel_path"]).read_bytes()[:16])

    # Convert all projects (project_id="") with keep_adopted_wav=False -> remaining 2 WAV takes convert too.
    colliding_mp3.unlink()
    with use_codec_for_tests(FakeMp3Codec()):
        prev_all = client.post(
            "/api/v1/diagnostics/convert-mp3/preview",
            json={"project_id": "", "keep_adopted_wav": False},
        ).raise_for_status().json()
        assert prev_all["wav_count"] == 2 and prev_all["skipped_adopted_count"] == 0

        res_all = client.post(
            "/api/v1/diagnostics/convert-mp3",
            json={"project_id": "", "keep_adopted_wav": False},
        ).raise_for_status().json()
    assert res_all["converted_count"] == 2 and res_all["skipped_adopted_count"] == 0
    assert not old_adopted_wav.exists() and not old_p2_wav.exists()

    adopted_after = _takes_of(client, p1_l1)[0]
    assert adopted_after["id"] == adopted_take["id"] and adopted_after["file_rel_path"].endswith(".mp3")
    line_after = client.get(f"/api/v1/projects/{p1}/lines").raise_for_status().json()["lines"][0]
    assert line_after["adopted_take_id"] == adopted_take["id"]

    integrity = client.get("/api/v1/diagnostics/integrity").raise_for_status().json()
    assert integrity["ok"] is True and integrity["missing_takes"] == 0 and integrity["unknown_files"] == 0
