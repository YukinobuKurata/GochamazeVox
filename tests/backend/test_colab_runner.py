"""Stage C2: the Colab runner with a fake Colab CLI (D-46, D-47).

The fake CLI keeps a folder as "Colab" and runs run_tasks.py there with the test fake worker,
so the whole path (package, background run, polling, download, checks, takes) is exercised
without Google. The real Colab is checked by hand (docs/RESEARCH.md R-7).
"""
from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import repo_root
from app.engine.engine import fake_worker_command
from app.main import create_app
from app.services import repo
from colab_runner.cli import SENTINEL, ColabCli, ColabError

FAKE_WORKER = repo_root() / "backend" / "app" / "engine" / "fake_worker.py"


class FakeColab:
    """Stands in for ColabCli. ``/content/gv`` is ``root`` on this PC."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.sessions_on_server: list[str] = []
        self.stopped: list[str] = []
        self.new_calls: list[str] = []
        self.unavailable: dict[str, int] = {}  # GPU -> how many tries fail with 503
        self.setup_fails = False
        self.poll_fails_after: int | None = None
        self.polls = 0
        self.runs: dict[str, subprocess.Popen[bytes]] = {}
        self.step_delay = "0.002"
        self.lock = threading.Lock()

    def _local(self, remote: str) -> Path:
        assert remote.startswith("/content/gv")
        return self.root / remote[len("/content/gv"):].lstrip("/")

    @staticmethod
    def _conf(script: Path) -> dict[str, Any]:
        text = script.read_text(encoding="ascii")
        compile(text, str(script), "exec")  # the real Colab runs it as Python
        m = re.search(r"^CONF = (\{.*\})$", text, flags=re.MULTILINE)
        assert m, "CONF not filled in"
        return ast.literal_eval(m.group(1))

    # --- the ColabCli methods the runner uses
    def new(self, name: str, gpu: str | None) -> None:
        self.new_calls.append(gpu or "CPU")
        left = self.unavailable.get(gpu or "", 0)
        if left:
            self.unavailable[gpu or ""] = left - 1
            raise ColabError("colab_gpu_unavailable", "503 Service Unavailable", transient=True)
        self.sessions_on_server.append(name)

    def stop(self, name: str) -> None:
        self.stopped.append(name)
        if name in self.sessions_on_server:
            self.sessions_on_server.remove(name)
        for proc in self.runs.values():
            if proc.poll() is None:
                proc.kill()

    def sessions(self) -> list[str]:
        return list(self.sessions_on_server)

    def usage(self) -> Any:
        return type("U", (), {"balance": 100.0, "rate_per_hour": 6.0, "assignments": 1})()

    def upload(self, name: str, local: Path, remote: str, retries: int = 3) -> None:
        target = self._local(remote)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(local, target)

    def download(self, name: str, remote: str, local: Path, retries: int = 3) -> None:
        shutil.copy2(self._local(remote), local)

    def exec_stream(self, name: str, script: Path):  # setup_env.py
        conf = self._conf(script)
        assert conf["commit"] and conf["model_repo"] and conf["watchdog_sec"] > 0
        yield '@@ {"event": "watchdog", "seconds": 900}'
        if self.setup_fails:
            yield '@@ {"event": "setup_failed", "step": "packages", "tail": "no"}'
            raise ColabError("colab_failed", "exec stream ended")
        yield '@@ {"event": "setup_step", "step": "model", "seconds": 1.0}'
        ready = {"event": "ready", "commit": conf["commit"], "checkpoint": "/content/gv/models/normal/model.safetensors",
                 "repo": str(FAKE_WORKER.parent), "gpu": "NVIDIA L4", "versions": {"torch": "fake"}}
        yield "@@ " + json.dumps(ready)
        yield SENTINEL

    def exec_file(self, name: str, script: Path, *, timeout: float = 0, call_timeout: float = 3600) -> str:
        conf = self._conf(script)
        if script.name.startswith("start_run"):
            run_dir = self.root / "runs" / conf["run_id"]
            pkg, out = run_dir / "pkg", run_dir / "out"
            out.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(self._local(conf["package"])) as zf:
                zf.extractall(pkg)
            log = (run_dir / "progress.log").open("ab")
            env = {**__import__("os").environ, "FAKE_WORKER_STEP_DELAY": self.step_delay}
            self.runs[conf["run_id"]] = subprocess.Popen(
                [sys.executable, "-u", str(pkg / "worker" / "run_tasks.py"), "--package", str(pkg), "--out", str(out),
                 "--repo", conf["repo"], "--checkpoint", conf["checkpoint"], "--worker", str(FAKE_WORKER),
                 "--chunk", str(conf["chunk"]), "--location", "colab"], stdout=log, stderr=subprocess.STDOUT, env=env)
            return "started\n" + SENTINEL
        # poll.py
        self.polls += 1
        if self.poll_fails_after is not None and self.polls > self.poll_fails_after:
            raise ColabError("colab_failed", "session not found")
        run_dir = self.root / "runs" / conf["run_id"]
        if conf["cancel"]:
            (run_dir / "out" / "CANCEL").write_text("")
        data = b""
        path = run_dir / "progress.log"
        if path.exists():
            with path.open("rb") as f:
                f.seek(conf["offset"])
                data = f.read()
            data = data[: data.rfind(b"\n") + 1]
        proc = self.runs.get(conf["run_id"])
        state = {"offset": conf["offset"] + len(data), "known": proc is not None,
                 "alive": proc is not None and proc.poll() is None, "returncode": None if proc is None else proc.poll()}
        if state["alive"] is False and proc is not None:  # read what was written before the exit
            with path.open("rb") as f:
                f.seek(conf["offset"])
                rest = f.read()
            data = rest
            state["offset"] = conf["offset"] + len(rest)
        return data.decode("utf-8", "replace") + "__GV_STATE__ " + json.dumps(state) + "\n" + SENTINEL


@pytest.fixture
def colab(tmp_path: Path) -> FakeColab:
    return FakeColab(tmp_path / "colab")


@pytest.fixture
def client(tmp_path: Path, colab: FakeColab) -> Any:
    app = create_app(tmp_path / "data", dist_dir=tmp_path / "no-dist", worker_command=lambda _s: fake_worker_command(),
                     colab_cli=lambda _s: colab)
    with TestClient(app, base_url="http://127.0.0.1:8766") as c:
        c.app.state.container.colab.sleep = lambda _s: None
        c.patch("/api/v1/settings", json={"model_normal_path": "Z:/gochamazevox-test-fixtures/model.safetensors", "colab_consented": True})
        yield c


def setup_lines(client: TestClient, n: int = 2) -> tuple[str, list[str]]:
    c = client.app.state.container
    with c.db.transaction() as conn:
        project = repo.create_project(conn, "Colab")
        ref = c.paths.characters_dir / "akari" / "refs" / "a.wav"
        ref.parent.mkdir(parents=True, exist_ok=True)
        ref.write_bytes(b"RIFF....WAVE")
        char = repo.create_character(conn, "akari", "あかり", voice_mode="reference")
        set_id = repo.add_ref_set(conn, char["id"], "ふだん用", is_default=True)
        repo.add_ref_clip(conn, set_id, "characters/akari/refs/a.wav", "sha-a")
        ids = [repo.create_line(conn, project["id"], source_id_text=str(i), order_value=i * 10, speaker="あかり",
                                text=f"セリフ{i}")["id"] for i in range(1, n + 1)]
    return project["id"], ids


def wait_idle(client: TestClient, timeout: float = 60) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        s = client.get("/api/v1/generation/status").json()
        if s["jobs"]["queued"] == 0 and s["jobs"]["running"] == 0 and s["current"] is None:
            return s
        time.sleep(0.05)
    raise AssertionError("generation did not finish")


def jobs(client: TestClient) -> list[dict[str, Any]]:
    return client.get("/api/v1/generation/jobs?active=false").json()


def takes(client: TestClient) -> list[dict[str, Any]]:
    with client.app.state.container.db.readonly() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM takes ORDER BY line_id, take_no")]


def enqueue(client: TestClient, project: str, ids: list[str], count: int, **extra: Any) -> Any:
    return client.post("/api/v1/generation/jobs", json={"project_id": project, "line_ids": ids, "count": count, "location": "colab", **extra})


def test_colab_needs_consent(client: TestClient) -> None:
    project, ids = setup_lines(client, 1)
    client.patch("/api/v1/settings", json={"colab_consented": False})
    r = enqueue(client, project, ids, 1)
    assert r.status_code == 409 and r.json()["error"]["code"] == "colab_consent_required"


@pytest.mark.parametrize("point", ["selected", "prepared"])
@pytest.mark.parametrize("cancel_all", [False, True])
def test_cancel_before_colab_batch(client, colab, monkeypatch, point, cancel_all) -> None:
    project, lines = setup_lines(client, 1)
    gen = client.app.state.container.generation
    selected = threading.Event()
    proceed = threading.Event()
    finished = threading.Event()
    calls = []
    run_batch = gen._run_batch
    prepare = gen._prepare
    run = gen.runners["colab"].run_batch

    def gate() -> None:
        selected.set()
        assert proceed.wait(10)

    def gated_run_batch(*args):
        try:
            if point == "selected":
                gate()
            run_batch(*args)
        finally:
            finished.set()

    def gated_prepare(*args):
        prepared = prepare(*args)
        if point == "prepared":
            gate()
        return prepared

    def track_call(tasks, *args, **kwargs):
        calls.extend(task["job_id"] for task in tasks)
        return run(tasks, *args, **kwargs)

    monkeypatch.setattr(gen, "_run_batch", gated_run_batch)
    monkeypatch.setattr(gen, "_prepare", gated_prepare)
    monkeypatch.setattr(gen.runners["colab"], "run_batch", track_call)
    try:
        job_id = enqueue(client, project, lines, 1).json()["job_ids"][0]
        assert selected.wait(10)
        canceled = client.post("/api/v1/generation/cancel") if cancel_all else client.delete(f"/api/v1/generation/jobs/{job_id}")
        assert canceled.status_code == 200
    finally:
        proceed.set()
    assert finished.wait(15)
    assert [(j["status"], j["done_count"]) for j in jobs(client)] == [("canceled", 0)]
    assert calls == [] and colab.new_calls == []
    assert takes(client) == []


def test_cancel_one_job_in_a_running_colab_batch(client, monkeypatch) -> None:
    project, (l1, l2) = setup_lines(client)
    exchange = client.app.state.container.exchange
    register = exchange.register
    stored, proceed = threading.Event(), threading.Event()

    def gate_after_first_take(*args, **kwargs):
        result = register(*args, **kwargs)
        if not stored.is_set():
            assert len(result) == 1
            stored.set()
            assert proceed.wait(10)
        return result

    monkeypatch.setattr(exchange, "register", gate_after_first_take)
    try:
        first, second = enqueue(client, project, [l1, l2], 5).json()["job_ids"]
        assert stored.wait(15)
        original = takes(client)
        assert len(original) == 1 and original[0]["job_id"] == first
        assert client.delete(f"/api/v1/generation/jobs/{first}").status_code == 200
    finally:
        proceed.set()
    wait_idle(client)
    assert [(j["id"], j["status"], j["done_count"]) for j in jobs(client)] == [
        (first, "canceled", 1), (second, "done", 5),
    ]
    assert [r for r in takes(client) if r["job_id"] == first] == original
    assert client.post(f"/api/v1/generation/jobs/{first}/retry").status_code == 200
    wait_idle(client)
    retried = [r for r in takes(client) if r["job_id"] == first]
    assert retried[:1] == original
    assert [r["seed"] for r in retried] == [original[0]["base_seed"] + i * 100000 for i in range(5)]


def test_switch_to_local_during_colab_upload_skips_the_remote_run(client, colab, monkeypatch) -> None:
    project, lines = setup_lines(client, 1)
    upload = colab.upload
    uploaded, proceed = threading.Event(), threading.Event()

    def gated_upload(*args, **kwargs):
        upload(*args, **kwargs)
        uploaded.set()
        assert proceed.wait(10)

    monkeypatch.setattr(colab, "upload", gated_upload)
    try:
        assert enqueue(client, project, lines, 2, base_seed=5).status_code == 200
        assert uploaded.wait(15)
        switched = client.post("/api/v1/generation/switch-to-local")
        assert switched.status_code == 200 and switched.json()["moved"] == 1
    finally:
        proceed.set()
    wait_idle(client)
    assert colab.runs == {}
    assert [(j["status"], j["options"]["location"], j["done_count"]) for j in jobs(client)] == [("done", "local", 2)]
    assert [(r["location"], r["seed"]) for r in takes(client)] == [("local", 5), ("local", 100005)]


def test_batch_on_colab_falls_back_and_records_takes(client: TestClient, colab: FakeColab) -> None:
    colab.unavailable = {"A100": 2}  # both tries of A100 are busy -> L4
    project, (l1, l2) = setup_lines(client)
    seen_steps: list[Any] = []
    bus = client.app.state.container.bus
    original_publish = bus.publish

    def publish(event: dict[str, Any]) -> None:
        current = (event.get("status") or {}).get("current") if event.get("type") == "status" else None
        if current and current.get("step") is not None:
            seen_steps.append(current["step"])
        original_publish(event)

    bus.publish = publish  # type: ignore[method-assign]
    assert enqueue(client, project, [l1, l2], 3).status_code == 200
    status = wait_idle(client)
    assert colab.new_calls == ["A100", "A100", "L4"] and len(colab.sessions_on_server) == 1
    assert [j["status"] for j in jobs(client)] == ["done", "done"] and status["takes"] == {"done": 6, "total": 6}
    rows = takes(client)
    assert len(rows) == 6 and {r["location"] for r in rows} == {"colab"} and {r["gpu_name"] for r in rows} == {"NVIDIA L4"}
    for line_id in (l1, l2):
        mine = [r for r in rows if r["line_id"] == line_id]
        assert [r["take_no"] for r in mine] == [1, 2, 3]
        assert [r["seed"] for r in mine] == [mine[0]["base_seed"] + i * 100000 for i in range(3)]
        assert all(r["job_id"] for r in mine)
    data_dir = client.app.state.container.paths.data_dir
    assert all((data_dir / r["file_rel_path"]).is_file() for r in rows)
    assert status["colab"]["state"] == "ready"  # kept for the next batch until idle
    assert all(isinstance(v, dict) for v in seen_steps)  # the progress bar reads {done, total}
    # A second batch reuses the session (no new GPU, no setup).
    assert enqueue(client, project, [l1], 2).status_code == 200
    wait_idle(client)
    assert colab.new_calls == ["A100", "A100", "L4"] and len(takes(client)) == 8
    session = colab.sessions_on_server[0]
    client.post("/api/v1/colab/stop")
    assert session in colab.stopped and client.get("/api/v1/colab/status").json()["runner"]["state"] == "stopped"


def test_gpu_wait_limit(client: TestClient, colab: FakeColab) -> None:
    colab.unavailable = {"A100": 99, "L4": 99, "T4": 99}
    client.patch("/api/v1/settings", json={"colab_wait_limit_min": 1, "colab_retry_wait_sec": 10})
    project, ids = setup_lines(client, 1)
    t0 = time.monotonic()
    fake_now = [0.0]

    def clock() -> float:  # each look at the clock is 7 s later
        fake_now[0] += 7.0
        return fake_now[0]

    client.app.state.container.colab.clock = clock
    assert enqueue(client, project, ids, 1).status_code == 200
    wait_idle(client)
    assert time.monotonic() - t0 < 30
    job = jobs(client)[0]
    assert job["status"] == "failed" and job["error_code"] == "colab_gpu_unavailable"
    assert colab.sessions_on_server == []


def test_cancel_on_colab(client: TestClient, colab: FakeColab) -> None:
    colab.step_delay = "0.05"
    project, (l1, l2) = setup_lines(client)
    assert enqueue(client, project, [l1, l2], 8).status_code == 200
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and not any(r["location"] == "colab" for r in takes(client)):
        time.sleep(0.05)
    client.post("/api/v1/generation/cancel")
    wait_idle(client)
    states = [j["status"] for j in jobs(client)]
    assert "canceled" in states and len(takes(client)) < 16
    run = next(iter(colab.runs.values()))
    assert run.wait(timeout=30) == 3  # run_tasks.py saw the CANCEL file


def test_setup_failure_stops_the_session(client: TestClient, colab: FakeColab) -> None:
    colab.setup_fails = True
    project, ids = setup_lines(client, 1)
    assert enqueue(client, project, ids, 1).status_code == 200
    wait_idle(client)
    job = jobs(client)[0]
    assert job["status"] == "failed" and job["error_code"] == "colab_setup_failed"
    assert colab.sessions_on_server == [] and colab.stopped


def test_lost_session_fails_the_rest(client: TestClient, colab: FakeColab) -> None:
    colab.poll_fails_after = 0
    project, ids = setup_lines(client, 1)
    assert enqueue(client, project, ids, 2).status_code == 200
    wait_idle(client)
    job = jobs(client)[0]
    assert job["status"] == "failed" and job["error_code"] == "colab_session_lost"
    assert client.get("/api/v1/colab/status").json()["runner"]["session"] is None
    # Trying again gets a new session.
    colab.poll_fails_after = None
    assert client.post(f"/api/v1/generation/jobs/{job['id']}/retry").status_code == 200
    wait_idle(client)
    assert jobs(client)[0]["status"] == "done" and len(colab.new_calls) == 2


def test_sweep_stops_only_this_apps_leftovers(client: TestClient, colab: FakeColab) -> None:
    colab.sessions_on_server = ["gochamazevox-abc123", "someone-else", "gochamazevox-def456"]
    stopped = client.app.state.container.colab.sweep(client.app.state.container.settings.get_all())
    assert sorted(stopped) == ["gochamazevox-abc123", "gochamazevox-def456"]
    assert colab.sessions_on_server == ["someone-else"]


def test_app_exit_stops_the_session(tmp_path: Path, colab: FakeColab) -> None:
    app = create_app(tmp_path / "data2", dist_dir=tmp_path / "no-dist", worker_command=lambda _s: fake_worker_command(),
                     colab_cli=lambda _s: colab)
    with TestClient(app, base_url="http://127.0.0.1:8766") as c:
        c.app.state.container.colab.sleep = lambda _s: None
        c.patch("/api/v1/settings", json={"model_normal_path": "Z:/gochamazevox-test-fixtures/model.safetensors", "colab_consented": True})
        project, ids = setup_lines(c, 1)
        assert enqueue(c, project, ids, 1).status_code == 200
        wait_idle(c)
        session = colab.sessions_on_server[0]
    assert session in colab.stopped and colab.sessions_on_server == []


# ------------------------------------------------------------------------------ the CLI wrapper
def _fake_run(outputs: list[tuple[int, str]]):
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        assert kwargs["shell"] is False and kwargs["stdin"] is subprocess.DEVNULL
        rc, out = outputs.pop(0)
        return subprocess.CompletedProcess(args, rc, out, "")

    return run, calls


def test_cli_wrapper(tmp_path: Path) -> None:
    run, calls = _fake_run([
        (0, "Current balance: 12.5 compute units\nUsage rate: 1.71/hr\nActive assignments: 1\n"),
        (1, "ColabRequestError: Failed to issue request POST ...accelerator=A100: Service Unavailable"),
        (1, "Please visit this URL to authorize ... Enter the authorization code:"),
        (0, "no sentinel here"),
        (0, "[gochamazevox-a1b2c3] m-s-usw | Hardware: GPU\n[other] x\n"),
    ])
    cli = ColabCli(tmp_path / "colab.exe", runner=run)
    usage = cli.usage()
    assert (usage.balance, usage.rate_per_hour, usage.assignments) == (12.5, 1.71, 1)
    with pytest.raises(ColabError) as busy:
        cli.new("gochamazevox-x", "A100")
    assert busy.value.code == "colab_gpu_unavailable" and busy.value.transient
    with pytest.raises(ColabError) as login:
        cli.usage()
    assert login.value.code == "colab_login_required"
    with pytest.raises(ColabError):
        cli.exec_file("s", tmp_path / "x.py")
    assert cli.sessions() == ["gochamazevox-a1b2c3", "other"]
    assert calls[1][1:] == ["new", "-s", "gochamazevox-x", "--gpu", "A100"]
    assert calls[3][1:4] == ["exec", "-s", "s"] and "--timeout" in calls[3]


def test_switch_to_local_while_waiting_for_a_gpu(client: TestClient, colab: FakeColab) -> None:
    colab.unavailable = {"A100": 10_000, "L4": 10_000, "T4": 10_000}
    project, (l1, l2) = setup_lines(client)
    container = client.app.state.container
    container.colab.sleep = lambda _s: time.sleep(0.01)
    assert enqueue(client, project, [l1, l2], 2).status_code == 200
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and (client.get("/api/v1/generation/status").json()["current"] or {}).get("stage") != "colab_provisioning":
        time.sleep(0.02)
    r = client.post("/api/v1/generation/switch-to-local")
    assert r.status_code == 200 and r.json()["moved"] == 2
    wait_idle(client)
    rows = takes(client)
    assert [j["status"] for j in jobs(client)] == ["done", "done"]
    assert len(rows) == 4 and {r["location"] for r in rows} == {"local"}


def test_exec_stream_does_not_wait_forever(tmp_path: Path) -> None:
    silent = tmp_path / "colab.cmd"  # a "CLI" that never prints anything
    silent.write_text(f'@"{sys.executable}" -c "import time; time.sleep(8)"\n', encoding="ascii")
    cli = ColabCli(silent)
    started = time.monotonic()
    with pytest.raises(ColabError) as stalled:
        list(cli.exec_stream("s", tmp_path / "x.py", first_line_sec=1))
    assert stalled.value.code == "colab_exec_stalled" and stalled.value.transient
    assert time.monotonic() - started < 6


def test_setup_that_never_starts_is_tried_again(client: TestClient, colab: FakeColab) -> None:
    original = colab.exec_stream
    calls = [0]

    def flaky(name: str, script: Path):
        calls[0] += 1
        if calls[0] == 1:
            raise ColabError("colab_exec_stalled", "no output", transient=True)
        yield from original(name, script)

    colab.exec_stream = flaky  # type: ignore[method-assign]
    project, ids = setup_lines(client, 1)
    assert enqueue(client, project, ids, 1).status_code == 200
    wait_idle(client)
    assert calls[0] == 2 and jobs(client)[0]["status"] == "done"


def test_setup_that_never_answers_fails_and_stops(client: TestClient, colab: FakeColab) -> None:
    def stalled(name: str, script: Path):
        raise ColabError("colab_exec_stalled", "no output", transient=True)
        yield  # pragma: no cover

    colab.exec_stream = stalled  # type: ignore[method-assign]
    project, ids = setup_lines(client, 1)
    assert enqueue(client, project, ids, 1).status_code == 200
    wait_idle(client)
    job = jobs(client)[0]
    assert job["status"] == "failed" and job["error_code"] == "colab_setup_failed"
    assert colab.sessions_on_server == [] and colab.stopped


def test_remote_scripts_are_python_with_their_settings(tmp_path: Path) -> None:
    from colab_runner.runner import render

    script = render("poll.py", {"root": "/content/gv", "run_id": "r1", "offset": 0, "cancel": False}, tmp_path)
    text = script.read_text(encoding="ascii")
    compile(text, "poll.py", "exec")
    assert "'cancel': False" in text and "false" not in text


def test_a_traceback_quoting_the_marker_is_not_success(tmp_path: Path) -> None:
    traceback = (
        "NameError Traceback (most recent call last)\n"
        "----> 1 CONF = {\"root\": \"/content/gv\", \"sentinel\": \"__GV_EXEC_OK__\", \"cancel\": false}\n"
        "NameError: name 'false' is not defined\n"
    )
    run, _ = _fake_run([(0, traceback), (0, "ok\n__GV_EXEC_OK__\n")])
    cli = ColabCli(tmp_path / "colab.exe", runner=run)
    with pytest.raises(ColabError):
        cli.exec_file("s", tmp_path / "x.py")
    assert "ok" in cli.exec_file("s", tmp_path / "x.py")


def test_polls_that_never_finish_end_the_run(client: TestClient, colab: FakeColab) -> None:
    original = colab.exec_file

    def broken_poll(name: str, script: Path, **kwargs: Any) -> str:
        if script.name.startswith("poll"):
            return "NameError: name 'false' is not defined"  # no state line
        return original(name, script, **kwargs)

    colab.exec_file = broken_poll  # type: ignore[method-assign]
    project, ids = setup_lines(client, 1)
    assert enqueue(client, project, ids, 1).status_code == 200
    wait_idle(client, timeout=30)
    job = jobs(client)[0]
    assert job["status"] == "failed" and job["error_code"] == "colab_session_lost"


# ------------------------------------------------------------------ stage F (G-1, G-2, G-3)
def _slow_cli(tmp_path: Path, seconds: int = 30) -> Path:
    slow = tmp_path / "colab.cmd"  # a "CLI" that takes long, like "colab new" while Colab is busy
    slow.write_text(f'@"{sys.executable}" -c "import time; time.sleep({seconds})"\n', encoding="ascii")
    return slow


def test_local_cli_success_and_timeout() -> None:
    cli = ColabCli(Path(sys.executable))
    assert cli.call("-c", "print('finished')").strip() == "finished"
    with pytest.raises(ColabError) as timed_out:
        cli.call("-c", "import time; time.sleep(10)", timeout=0.5)
    assert timed_out.value.code == "colab_failed" and timed_out.value.transient
    assert cli.call("-c", "print('next')").strip() == "next"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows launcher and child process")
def test_closing_stream_stops_child(tmp_path: Path) -> None:
    import _winapi

    slow = tmp_path / "colab.cmd"
    slow.write_text(
        f'@"{sys.executable}" -u -c "import os,time; print(os.getpid()); time.sleep(15)"\n',
        encoding="ascii",
    )
    stream = ColabCli(slow).exec_stream("s", tmp_path / "x.py", first_line_sec=5)
    child = _winapi.OpenProcess(0x00100000, False, int(next(stream)))  # SYNCHRONIZE
    try:
        assert _winapi.WaitForSingleObject(child, 0) == _winapi.WAIT_TIMEOUT
        stream.close()
        assert _winapi.WaitForSingleObject(child, 2000) == _winapi.WAIT_OBJECT_0
    finally:
        _winapi.CloseHandle(child)


def test_a_cli_call_ends_at_once_when_aborted(tmp_path: Path) -> None:
    cli = ColabCli(_slow_cli(tmp_path))
    started = time.monotonic()
    cli.abort = lambda: time.monotonic() - started > 1.0
    with pytest.raises(ColabError) as aborted:
        cli.new("gochamazevox-x", "A100")
    assert aborted.value.code == "colab_aborted"
    assert time.monotonic() - started < 6
    started = time.monotonic()
    with pytest.raises(ColabError) as aborted_stream:
        list(cli.exec_stream("s", tmp_path / "x.py", first_line_sec=60))
    assert aborted_stream.value.code == "colab_aborted"
    assert time.monotonic() - started < 6


class BlockingNew(FakeColab):
    """``colab new`` that only answers after a long time (the 503 takes about 3 minutes)."""

    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.abort: Any = None
        self.waiting = threading.Event()

    def new(self, name: str, gpu: str | None) -> None:
        self.new_calls.append(gpu or "CPU")
        self.sessions_on_server.append(name)  # Colab made it, but the answer has not come yet
        self.waiting.set()
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if self.abort and self.abort():
                raise ColabError("colab_aborted", "stopped: new")
            time.sleep(0.02)


@pytest.mark.parametrize("action", ["cancel", "switch-to-local"])
def test_cancel_while_waiting_for_a_gpu_is_quick_and_gives_it_back(tmp_path: Path, action: str) -> None:
    colab = BlockingNew(tmp_path / "colab")
    app = create_app(tmp_path / "data", dist_dir=tmp_path / "no-dist", worker_command=lambda _s: fake_worker_command(),
                     colab_cli=lambda _s: colab)
    with TestClient(app, base_url="http://127.0.0.1:8766") as client:
        client.app.state.container.colab.sleep = lambda _s: None
        client.patch("/api/v1/settings", json={"model_normal_path": "Z:/gochamazevox-test-fixtures/model.safetensors", "colab_consented": True})
        project, ids = setup_lines(client, 1)
        assert enqueue(client, project, ids, 1).status_code == 200
        assert colab.waiting.wait(20)
        started = time.monotonic()
        path = "/api/v1/generation/cancel" if action == "cancel" else "/api/v1/generation/switch-to-local"
        assert client.post(path).status_code == 200
        wait_idle(client, timeout=30)
        assert time.monotonic() - started < 5
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and colab.sessions_on_server:
            time.sleep(0.05)
        assert colab.sessions_on_server == [] and colab.stopped  # the GPU made meanwhile was given back
        status = client.get("/api/v1/colab/status").json()["runner"]
        assert status["state"] == "stopped" and status["session"] is None
        if action == "switch-to-local":
            assert {r["location"] for r in takes(client)} == {"local"}


def test_stop_colab_answers_at_once_and_shows_stopping(client: TestClient, colab: FakeColab) -> None:
    project, ids = setup_lines(client, 1)
    assert enqueue(client, project, ids, 1).status_code == 200
    wait_idle(client)
    runner = client.app.state.container.colab
    assert runner.session and runner.state == "ready"
    assert runner.snapshot()["balance"] == 100.0  # G-3: the last balance from the CLI
    release_gate = threading.Event()
    original_stop = colab.stop

    def slow_stop(name: str) -> None:
        release_gate.wait(10)
        original_stop(name)

    colab.stop = slow_stop  # type: ignore[method-assign]
    started = time.monotonic()
    r = client.post("/api/v1/colab/stop")
    assert r.status_code == 200 and r.json()["state"] == "stopping"
    assert time.monotonic() - started < 2
    assert client.get("/api/v1/colab/status").json()["runner"]["state"] == "stopping"
    release_gate.set()
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and runner.state != "stopped":
        time.sleep(0.05)
    assert runner.state == "stopped" and colab.sessions_on_server == []
