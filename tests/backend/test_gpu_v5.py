"""Real Irodori-TTS v5 on the local GPU (stage 2). Not part of the automated tests.

Run:  set GOCHAMAZEVOX_GPU_TEST_DIR=<empty folder for the data and the report>
      set GOCHAMAZEVOX_GPU_TEST_REFS=<folder with single.wav and part_*.wav>
      uv run pytest -m gpu -s ../tests/backend/test_gpu_v5.py
Settings come from ITTS_V5_DIR, ITTS_V5_MODEL_NORMAL and ITTS_V5_MODEL_INT8.
"""
from __future__ import annotations

import array
import hashlib
import json
import os
import shutil
import time
import wave
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services import repo

pytestmark = pytest.mark.gpu
OUT = os.environ.get("GOCHAMAZEVOX_GPU_TEST_DIR")
REFS = os.environ.get("GOCHAMAZEVOX_GPU_TEST_REFS")


def _samples(path: Path) -> array.array:
    with wave.open(str(path), "rb") as wav:
        assert wav.getsampwidth() == 2, "expected 16-bit PCM"
        data = array.array("h")
        data.frombytes(wav.readframes(wav.getnframes()))
        return data


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _wait(client: TestClient, timeout: float = 900) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status = client.get("/api/v1/generation/status").json()
        if status["jobs"]["queued"] == 0 and status["jobs"]["running"] == 0 and status["current"] is None:
            return status
        time.sleep(0.5)
    raise AssertionError("timeout")


@pytest.mark.skipif(not (OUT and REFS), reason="set GOCHAMAZEVOX_GPU_TEST_DIR and GOCHAMAZEVOX_GPU_TEST_REFS")
def test_real_v5_generation() -> None:
    data_dir = Path(OUT) / "data"
    assert not data_dir.exists(), "use an empty folder"
    refs = Path(REFS)
    app = create_app(data_dir, dist_dir=Path(OUT) / "no-dist")
    report: dict[str, Any] = {"cases": {}}
    with TestClient(app, base_url="http://127.0.0.1:8766") as client:
        c = app.state.container
        client.patch("/api/v1/settings", json={
            "itts_v5_dir": os.environ["ITTS_V5_DIR"],
            "model_normal_path": os.environ["ITTS_V5_MODEL_NORMAL"],
            "model_int8_path": os.environ["ITTS_V5_MODEL_INT8"],
            "model_kind": "normal",
        })
        env = client.get("/api/v1/env/check", params={"deep": True}).json()
        report["env"] = env
        assert env["ok"], env

        clip_dir = data_dir / "characters" / "akari" / "refs"
        clip_dir.mkdir(parents=True)
        parts = sorted(refs.glob("part_*.wav"))
        for src in [refs / "single.wav", *parts]:
            shutil.copy2(src, clip_dir / src.name)
        texts = {
            "t1": "おはよう。今日もいい天気だね。",
            "t2": "えっ、本当に？それはびっくりだよ！",
        }
        with c.db.transaction() as conn:
            project = repo.create_project(conn, "GPU確認")
            akari = repo.create_character(conn, "akari", "あかり", voice_mode="reference")
            single = repo.add_ref_set(conn, akari["id"], "ふだん用", is_default=True)
            repo.add_ref_clip(conn, single, "characters/akari/refs/single.wav", _sha(clip_dir / "single.wav"))
            concat = repo.add_ref_set(conn, akari["id"], "5本つなげた", is_default=False)
            for part in parts:
                repo.add_ref_clip(conn, concat, f"characters/akari/refs/{part.name}", _sha(clip_dir / part.name))
            rows = {
                "ref_single": dict(speaker="あかり", text=texts["t1"]),
                "ref_concat": dict(speaker="あかり", text=texts["t1"], ref_set_name="5本つなげた"),
                "voice_caption": dict(speaker="店員", text=texts["t1"], voice_caption="落ち着いた低めの声の若い女性"),
                "no_voice": dict(speaker="店員", text=texts["t1"]),
                "tags": dict(speaker="あかり", text="<whisper>ないしょだよ</whisper>、また明日ね。"),
                "cfg_override": dict(speaker="あかり", text=texts["t2"], cfg_override_json={"speaker": 3, "tag": 7}),
                "speed_1_0": dict(speaker="あかり", text=texts["t2"], seed=777),
                "speed_1_25": dict(speaker="あかり", text=texts["t2"], seed=777, speed=1.25),
                "style": dict(speaker="あかり", text=texts["t2"], style_caption="驚いて、少し早口で"),
            }
            ids = {}
            for n, (name, values) in enumerate(rows.items(), start=1):
                ids[name] = repo.create_line(conn, project["id"], source_id_text=str(n), order_value=n, **values)["id"]

        def run(names: list[str], count: int, **extra: Any) -> float:
            started = time.monotonic()
            r = client.post("/api/v1/generation/jobs", json={"project_id": project["id"], "line_ids": [ids[n] for n in names], "count": count, **extra})
            assert r.status_code == 200, r.text
            _wait(client)
            return time.monotonic() - started

        def takes(name: str) -> list[dict[str, Any]]:
            with c.db.readonly() as conn:
                return [dict(t) for t in conn.execute("SELECT * FROM takes WHERE line_id = ? ORDER BY take_no", (ids[name],))]

        report["first_job_seconds_incl_load"] = run(["ref_single"], 4)
        report["normal_batch_seconds"] = run([n for n in rows if n != "ref_single"], 1)
        with c.db.readonly() as conn:
            failed = [dict(j) for j in conn.execute("SELECT line_id, error_code, error_detail FROM generation_jobs WHERE status != 'done'")]
        report["failed_jobs"] = failed
        assert not failed, failed

        # D-2: candidate 2 of a 4-take call, generated again alone with its recorded seed.
        four = takes("ref_single")
        run(["ref_single"], 1, base_seed=four[2]["seed"])
        again = takes("ref_single")[4]
        a, b = _samples(data_dir / four[2]["file_rel_path"]), _samples(data_dir / again["file_rel_path"])
        diff = max((abs(x - y) for x, y in zip(a, b, strict=False)), default=0)
        report["d2_same_seed"] = {"seed": again["seed"], "len_batch": len(a), "len_single": len(b), "max_abs_diff": diff,
                                  "identical_files": _sha(data_dir / four[2]["file_rel_path"]) == _sha(data_dir / again["file_rel_path"])}

        # D-5: speed 1.25 must be shorter than 1.0 (same seed, text and voice).
        slow, fast = takes("speed_1_0")[0], takes("speed_1_25")[0]
        report["d5_speed"] = {"duration_1_0": slow["duration_sec"], "duration_1_25": fast["duration_sec"],
                              "ratio": round(fast["duration_sec"] / slow["duration_sec"], 3)}

        # INT8 (decision 24-1)
        client.patch("/api/v1/settings", json={"model_kind": "int8"})
        report["int8_job_seconds_incl_load"] = run(["ref_single", "voice_caption"], 2)
        report["vram_release"] = client.post("/api/v1/env/release-vram").json()

        for name in rows:
            report["cases"][name] = [
                {"take": t["take_no"], "file": t["file_rel_path"], "seconds": t["duration_sec"], "seed": t["seed"],
                 "model": json.loads(t["conditions_json"])["model"]["kind"],
                 "head_trim_sec": json.loads(t["conditions_json"])["head_trim_sec"],
                 "messages": [m for m in json.loads(t["conditions_json"])["messages"] if m.startswith("warning")]}
                for t in takes(name)
            ]
        report["engine"] = client.get("/api/v1/generation/status").json()["engine"]
    (Path(OUT) / "gpu-check-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    assert report["d5_speed"]["ratio"] < 0.95
