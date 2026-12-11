"""Stage C1: generation tasks, the local runner, and the task package export/import (D-41..D-44)."""
from __future__ import annotations

import json
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import repo_root
from app.domain.task import (
    TaskError,
    build_task,
    public_task,
    take_seed,
    validate_task,
    worker_request,
)
from app.engine.engine import fake_worker_command
from app.main import create_app
from app.services import repo

FAKE_WORKER = repo_root() / "backend" / "app" / "engine" / "fake_worker.py"
RUN_TASKS = repo_root() / "backend" / "worker" / "run_tasks.py"
SHA = "a" * 64


# ------------------------------------------------------------------------------- the task
def _plan(refs: list[Path], **extra: Any) -> SimpleNamespace:
    values = dict(ref_paths=refs, ref_sha256=[SHA] * len(refs), si_path=None, si_sha256=None, lora_path=None,
                  lora_sha256=None, mode="reference", character_slug="akari", ref_set_name="ふだん用", speed=1.0, warnings=[])
    values.update(extra)
    return SimpleNamespace(**values)


def _task(tmp_path: Path, refs: list[Path], count: int = 3, first: int = 0) -> dict[str, Any]:
    fields = {"text": "こんにちは", "style_caption": None, "duration_scale": 1.0, "cfg_scale_text": 3.0}
    fields["ref_wav" if len(refs) == 1 else "ref_wavs"] = [str(r) for r in refs] if len(refs) > 1 else str(refs[0])
    return build_task(
        line_id="line-1", project_id="p", fields=fields, plan=_plan(refs), data_dir=tmp_path, fingerprint="fp",
        fingerprint_parts={"text": "x"}, model_kind="normal", base_seed=1000, first_index=first, count=count,
        out_names=[f"n{i}.wav" for i in range(count)], job_id="job-1",
    )


def test_task_has_no_paths_and_localizes_files(tmp_path: Path) -> None:
    refs = [tmp_path / "characters" / "a" / "refs" / "x.wav"]
    task = _task(tmp_path, refs, count=3, first=4)
    assert "ref_wav" not in task["request"] and task["files"][0]["rel_path"] == "characters/a/refs/x.wav"
    req = worker_request(task, lambda f: Path("/remote") / f["sha256"], first=1, count=2)
    assert req["ref_wav"].replace("\\", "/") == f"/remote/{SHA}"
    assert req["num_candidates"] == 2 and req["seed"] == 1000 + 5 * 100000 == take_seed(task, 1)
    public = public_task(task)
    assert "rel_path" not in public["files"][0] and "out_names" not in public and "job_id" not in public
    many = _task(tmp_path, [tmp_path / "a.wav", tmp_path / "b.wav"])
    assert len(worker_request(many, lambda f: Path(f["name"]))["ref_wavs"]) == 2


@pytest.mark.parametrize("change", [
    {"schema": "other"}, {"count": 0}, {"count": 201}, {"model_kind": "big"},
    {"request": {"seed": 1}}, {"request": {"ref_wav": "C:/x.wav"}}, {"task_id": "../x"},
])
def test_task_validation_refuses_bad_tasks(tmp_path: Path, change: dict[str, Any]) -> None:
    task = public_task(_task(tmp_path, [tmp_path / "a.wav"]))
    task["files"][0]["sha256"] = SHA
    validate_task(task)  # the unchanged task is fine
    with pytest.raises(TaskError):
        validate_task({**task, **change})
    bad_sha = json.loads(json.dumps(task))
    bad_sha["files"][0]["sha256"] = "sha-a"
    with pytest.raises(TaskError):
        validate_task(bad_sha)


# -------------------------------------------------------------------------- the app side
@pytest.fixture
def client(tmp_path: Path) -> Any:
    app = create_app(tmp_path / "data", dist_dir=tmp_path / "no-dist", worker_command=lambda _s: fake_worker_command())
    with TestClient(app, base_url="http://127.0.0.1:8766") as c:
        c.patch("/api/v1/settings", json={"model_normal_path": "Z:/gochamazevox-test-fixtures/model.safetensors"})
        yield c


def setup_lines(client: TestClient, n: int = 2, generate_off: tuple[int, ...] = ()) -> tuple[str, list[str]]:
    c = client.app.state.container
    with c.db.transaction() as conn:
        project = repo.create_project(conn, "外で生成")
        ref = c.paths.characters_dir / "akari" / "refs" / "a.wav"
        ref.parent.mkdir(parents=True, exist_ok=True)
        ref.write_bytes(b"RIFF....WAVE")
        char = repo.create_character(conn, "akari", "あかり", voice_mode="reference")
        set_id = repo.add_ref_set(conn, char["id"], "ふだん用", is_default=True)
        repo.add_ref_clip(conn, set_id, "characters/akari/refs/a.wav", "sha-a")
        ids = [repo.create_line(conn, project["id"], source_id_text=str(i), order_value=i * 10, speaker="あかり",
                                text=f"セリフ{i}", generate=0 if i in generate_off else 1)["id"] for i in range(1, n + 1)]
    return project["id"], ids


def wait_idle(client: TestClient, timeout: float = 30) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        s = client.get("/api/v1/generation/status").json()
        if s["jobs"]["queued"] == 0 and s["jobs"]["running"] == 0 and s["current"] is None:
            return
        time.sleep(0.05)
    raise AssertionError("generation did not finish")


def takes_of(client: TestClient, line_id: str) -> list[dict[str, Any]]:
    with client.app.state.container.db.readonly() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM takes WHERE line_id = ? ORDER BY take_no", (line_id,))]


def test_local_takes_record_where_they_were_made(client: TestClient) -> None:
    project, (l1, _) = setup_lines(client)
    assert client.post("/api/v1/generation/jobs", json={"project_id": project, "line_ids": [l1], "count": 6}).status_code == 200
    wait_idle(client)
    takes = takes_of(client, l1)
    assert [t["location"] for t in takes] == ["local"] * 6
    assert len({t["task_id"] for t in takes}) == 2  # 6 takes = two calls of 4 + 2, one task each
    assert [t["seed"] for t in takes] == [takes[0]["base_seed"] + i * 100000 for i in range(6)]
    conditions = json.loads(takes[0]["conditions_json"])
    assert conditions["location"] == "local" and conditions["request"]["ref_wav"].endswith("a.wav")


def test_unknown_location_is_refused(client: TestClient) -> None:
    project, (l1, _) = setup_lines(client)
    r = client.post("/api/v1/generation/jobs", json={"project_id": project, "line_ids": [l1], "count": 1, "location": "mars"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "location_unavailable"


def export(client: TestClient, project: str, ids: list[str], count: int = 3, **extra: Any) -> dict[str, Any]:
    r = client.post("/api/v1/generation/tasks/export", json={"project_id": project, "line_ids": ids, "count": count, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def run_package(package_zip: Path, work: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    pkg = work / "pkg"
    if not pkg.exists():
        with zipfile.ZipFile(package_zip) as zf:
            zf.extractall(pkg)
    return subprocess.run(
        [sys.executable, str(pkg / "worker" / "run_tasks.py"), "--package", str(pkg), "--out", str(work / "results"),
         "--repo", str(FAKE_WORKER.parent), "--checkpoint", str(work / "model.safetensors"), "--worker", str(FAKE_WORKER),
         *extra],
        capture_output=True, text=True, encoding="utf-8", timeout=120,
    )


def test_export_writes_a_package_without_paths_of_this_pc(client: TestClient, tmp_path: Path) -> None:
    project, ids = setup_lines(client, 3, generate_off=(2,))
    out = export(client, project, ids, count=2)
    assert out["tasks"] == 2 and out["takes"] == 4 and out["skipped"] == [{"line_id": ids[1], "reason": "generate_off"}]
    with zipfile.ZipFile(out["package_path"]) as zf:
        names = set(zf.namelist())
        package = json.loads(zf.read("task-package.json"))
    assert {"task-package.json", "README.txt", "worker/itts_v5_worker.py", "worker/run_tasks.py"} <= names
    assert len([n for n in names if n.startswith("files/")]) == 1  # the same reference file once
    text = json.dumps(package, ensure_ascii=False)
    assert str(tmp_path) not in text and "rel_path" not in text and "characters/" not in text
    for task in package["tasks"]:
        validate_task(task)  # strict: real SHA-256 values


def test_run_elsewhere_then_import(client: TestClient, tmp_path: Path) -> None:
    project, (l1, l2) = setup_lines(client)
    out = export(client, project, [l1, l2], count=3)
    work = tmp_path / "elsewhere"
    run = run_package(Path(out["package_path"]), work, "--chunk", "2")
    assert run.returncode == 0, run.stdout + run.stderr
    events = [json.loads(line[3:]) for line in run.stdout.splitlines() if line.startswith("@@ ")]
    assert [e["event"] for e in events].count("take") == 6 and events[-1] == {"event": "done", "failed": False}

    report = client.post("/api/v1/generation/tasks/import", json={"path": str(work / "results")}).json()
    assert report["imported"] == 6 and report["errors"] == [] and report["changed_line_ids"] == []
    takes = takes_of(client, l1)
    assert [t["location"] for t in takes] == ["external"] * 3 and [t["take_no"] for t in takes] == [1, 2, 3]
    assert [t["seed"] for t in takes] == [takes[0]["base_seed"] + i * 100000 for i in range(3)]
    data_dir = client.app.state.container.paths.data_dir
    assert all((data_dir / t["file_rel_path"]).is_file() for t in takes)
    lines = client.get(f"/api/v1/projects/{project}/lines").json()["lines"]
    assert all(not line["stale"] for line in lines if line["id"] in (l1, l2))

    # Importing the same results again adds nothing; a ZIP of them is accepted too.
    archive = tmp_path / "results.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for f in (work / "results").iterdir():
            zf.write(f, f"results/{f.name}")
    again = client.post("/api/v1/generation/tasks/import", json={"path": str(archive)}).json()
    assert again["imported"] == 0 and again["duplicates"] == 6


def test_run_tasks_continues_and_cancels(client: TestClient, tmp_path: Path) -> None:
    project, (l1, _) = setup_lines(client)
    out = export(client, project, [l1], count=2)
    work = tmp_path / "elsewhere"
    (work / "results").mkdir(parents=True)
    (work / "results" / "CANCEL").write_text("")
    assert run_package(Path(out["package_path"]), work).returncode == 3
    (work / "results" / "CANCEL").unlink()
    assert run_package(Path(out["package_path"]), work).returncode == 0
    first = json.loads((work / "results" / "results.json").read_text(encoding="utf-8"))
    assert run_package(Path(out["package_path"]), work).returncode == 0  # nothing left to do
    second = json.loads((work / "results" / "results.json").read_text(encoding="utf-8"))
    assert first["results"] == second["results"] and len(second["results"][0]["takes"]) == 2


def test_import_refuses_tampered_results(client: TestClient, tmp_path: Path) -> None:
    project, (l1, _) = setup_lines(client)
    out = export(client, project, [l1], count=3)
    work = tmp_path / "elsewhere"
    assert run_package(Path(out["package_path"]), work).returncode == 0
    results_file = work / "results" / "results.json"
    results = json.loads(results_file.read_text(encoding="utf-8"))
    takes = results["results"][0]["takes"]
    takes[0]["sha256"] = "0" * 64
    takes[1]["seed"] += 1
    results["results"].append({"task_id": "tunknown", "takes": [], "messages": [], "error": None})
    results_file.write_text(json.dumps(results), encoding="utf-8")
    report = client.post("/api/v1/generation/tasks/import", json={"path": str(work / "results")}).json()
    codes = sorted(e["code"] for e in report["errors"])
    assert codes == ["seed_mismatch", "sha256_mismatch", "unknown_task"] and report["imported"] == 1


def test_import_refuses_zip_slip(client: TestClient, tmp_path: Path) -> None:
    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as zf:
        zf.writestr("../../outside.json", "{}")
    r = client.post("/api/v1/generation/tasks/import", json={"path": str(evil)})
    assert r.status_code == 422 and r.json()["error"]["code"] == "unsafe_archive"
    assert not (tmp_path / "outside.json").exists()
    assert client.post("/api/v1/generation/tasks/import", json={"path": "relative/path"}).status_code == 404


def test_import_reports_lines_changed_since_export(client: TestClient, tmp_path: Path) -> None:
    project, (l1, _) = setup_lines(client)
    out = export(client, project, [l1], count=1)
    assert client.patch(f"/api/v1/lines/{l1}", json={"text": "書き出した後で直したセリフ"}).status_code == 200
    work = tmp_path / "elsewhere"
    assert run_package(Path(out["package_path"]), work).returncode == 0
    report = client.post("/api/v1/generation/tasks/import", json={"path": str(work / "results")}).json()
    assert report["imported"] == 1 and report["changed_line_ids"] == [l1]
    line = next(x for x in client.get(f"/api/v1/projects/{project}/lines").json()["lines"] if x["id"] == l1)
    assert line["stale"]  # the take was made from the old text, so the line asks to be remade


def test_a_lora_folder_travels_in_the_package(client: TestClient, tmp_path: Path) -> None:
    """Stage 6 CO-3: a speaker with a LoRA can be generated on Colab and in exported tasks too."""
    import hashlib

    project, ids = setup_lines(client, 1)
    c = client.app.state.container
    lora = c.paths.characters_dir / "akari" / "lora" / "x"
    lora.mkdir(parents=True)
    for name in ("adapter_config.json", "adapter_model.safetensors", "irodori_lora_metadata.json"):
        (lora / name).write_bytes(name.encode())
    sha = hashlib.sha256(b"adapter_model.safetensors").hexdigest()
    with c.db.transaction() as conn:
        conn.execute("UPDATE characters SET lora_rel_path = ?, lora_sha256 = ? WHERE slug = 'akari'",
                     ("characters/akari/lora/x", sha))
    out = export(client, project, ids, count=1)
    assert out["tasks"] == 1 and out["skipped"] == []
    with zipfile.ZipFile(out["package_path"]) as zf:
        names = set(zf.namelist())
        package = json.loads(zf.read("task-package.json"))
    assert {f"files/lora-{sha}/adapter_config.json", f"files/lora-{sha}/adapter_model.safetensors",
            f"files/lora-{sha}/irodori_lora_metadata.json"} <= names
    entry = next(f for f in package["tasks"][0]["files"] if f["field"] == "lora_adapter")
    assert entry["archive_path"] == f"files/lora-{sha}" and entry["sha256"] == sha
    run = run_package(Path(out["package_path"]), tmp_path / "elsewhere")
    assert run.returncode == 0, run.stdout + run.stderr
    report = client.post("/api/v1/generation/tasks/import", json={"path": str(tmp_path / "elsewhere" / "results")}).json()
    assert report["imported"] == 1 and report["errors"] == []
