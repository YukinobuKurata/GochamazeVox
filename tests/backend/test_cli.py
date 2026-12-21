"""Exercise real command, MCP stdio and HTTP boundaries without production data."""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import uvicorn
from test_generation import setup_project

from app.engine.engine import fake_worker_command
from app.local_client import Client
from app.main import create_app

BACKEND = Path(__file__).resolve().parents[2] / "backend"


@contextmanager
def local_server(data, dist=None):
    app = create_app(data, dist_dir=dist or data / "no-dist",
                     worker_command=lambda _: fake_worker_command({"FAKE_WORKER_STEP_DELAY": "0"}))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", ws="none"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            until = time.monotonic() + 60
            while not server.started:
                assert thread.is_alive() and time.monotonic() < until
                time.sleep(.01)
            client = Client(url)
            client.call("PATCH", "/settings", {"model_normal_path": "Z:/gochamazevox-test-fixtures/model.safetensors"})
            yield url, client, SimpleNamespace(app=app)
        finally:
            server.should_exit = True
            thread.join(timeout=30)
            assert not thread.is_alive()


def cli(url, *args, code=0):
    result = subprocess.run([sys.executable, "-B", "-m", "app.cli", *args, "--url", url, "--json", "--quiet"],
                            cwd=BACKEND, capture_output=True, encoding="utf-8", timeout=45)
    assert result.returncode == code, (result.stdout, result.stderr)
    assert len(result.stdout.splitlines()) == 1
    assert bool(result.stderr) == bool(code)
    return json.loads(result.stdout)


def stdio(url, calls):
    commands = [{"method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                {"method": "tools/list"}]
    commands.extend({"method": "tools/call", "params": {"name": name, "arguments": args}} for name, args in calls)
    data = [json.dumps({"jsonrpc": "2.0", "id": i + 1, **message}) for i, message in enumerate(commands)]
    data.insert(1, '{"jsonrpc":"2.0","method":"notifications/initialized"}')
    result = subprocess.run([sys.executable, str(BACKEND / "mcp_server.py"), "--url", url], cwd=BACKEND,
                            input="\n".join(data) + "\n", encoding="utf-8", capture_output=True, timeout=45, check=True)
    replies = [json.loads(line) for line in result.stdout.splitlines()]
    assert [r["id"] for r in replies] == list(range(1, len(commands) + 1))
    assert replies[0]["result"]["protocolVersion"] == "2025-06-18"
    assert len(replies[1]["result"]["tools"]) == 31
    return [(r["result"]["isError"], json.loads(r["result"]["content"][0]["text"])) for r in replies[2:]]


def test_cli_and_mcp(tmp_path):
    data = tmp_path / "テスト データ"
    with local_server(data) as (url, client, holder):
        pid, lines = setup_project(holder, [{}, {}, {"generate": 0}])
        selected = ("--project-id", pid, "--filter", "ungenerated")
        assert "request_id" in cli(url, "health")["automation"]
        assert cli(url, "project", "list")[0]["name"] == "朝の公園"
        assert len(cli(url, "line", "list", *selected)) == 2
        args = ("generate", *selected, "--takes", "3")
        preview = cli(url, *args, "--dry-run")
        assert preview["total"] == 6 and not client.call("GET", "/generation/jobs?active=false")
        request = (*args, "--request-id", "demo", "--wait")
        result = cli(url, *request, "--preview-token", preview["preview_token"])
        assert result["status"] == "done" and result["done"] == 6
        assert cli(url, *request)["reconnected"]
        assert cli(url, *request, "--mode", "total", code=3)["error"] == "request_conflict"
        assert cli(url, "job", "status", "--request-id", "demo")["done"] == 6
        assert len(client.call("GET", "/generation/jobs?active=false")) == 2
        take = client.call("GET", f"/lines/{lines[0]}/takes")[0]
        client.call("POST", f"/lines/{lines[0]}/adopt", {"take_id": take["id"]})
        exported = cli(url, "export", "--project-id", pid, "--dry-run")
        assert not Path(exported["folder"]).exists()
        assert exported["audio_count"] == 1 and exported["unadopted_count"] == 1
        good, bad, actual = stdio(url, [("get_request", {"request_id": "demo"}),
                                       ("get_job", {"job_id": "missing"}),
                                       ("export_audio", {"project_id": pid, "per_line_srt": True})])
        assert not good[0] and good[1]["job_ids"] == result["job_ids"]
        assert bad[0] and bad[1]["status"] == 404
        assert not actual[0] and (Path(actual[1]["folder"]) / "manifest.json").exists()
        history = client.call("GET", f"/projects/{pid}/activity?origin=CLI")
        assert sorted(r["result"] for r in history) == ["done", "done", "queued", "queued"]
        assert all(r["request_id"] == "demo" for r in history)
    with local_server(data) as (url, client, _):
        assert cli(url, *request)["done"] == 6
        assert cli(url, "export", "--project-id", pid)["audio_count"] == 1
        assert len(client.call("GET", f"/lines/{lines[0]}/takes")) == 3
    assert cli(url, "health", code=2)["error"] == "unavailable"
    assert cli(url, "generate", code=1)["error"] == "invalid_arguments"


def test_cli_recovery_and_errors(tmp_path, monkeypatch):
    from app.engine.client import WorkerCrashed

    with local_server(tmp_path / "partial") as (url, client, holder):
        pid, (line,) = setup_project(holder, [{}])
        service = holder.app.state.container.generation
        runner = service.runners["local"]
        runner.chunk_size = 2
        run = runner.run
        sizes = []

        def fail_once(task, *args, **kwargs):
            sizes.append(task["count"])
            if len(sizes) == 2:
                raise WorkerCrashed()
            return run(task, *args, **kwargs)

        monkeypatch.setattr(runner, "run", fail_once)
        args = ("generate", "--project-id", pid, "--line-id", line, "--takes", "3", "--request-id", "recovery")
        receipt = cli(url, *args)
        assert receipt["status"] == "accepted"
        failed = cli(url, "job", "status", "--request-id", "recovery", "--wait", code=4)
        assert failed["status"] == "partial" and failed["done"] == 2
        job = failed["job_ids"][0]
        assert cli(url, "job", "retry", "--job-id", job, "--wait")["done"] == 3
        assert sizes == [2, 1, 1]
        assert cli(url, "job", "retry", "--job-id", job, code=3)["error"] == "job_not_failed"
        service.pause()
        queued = cli(url, *args[:-1], "timeout", "--wait", "--timeout", "0.000001", code=5)
        assert queued["request_id"] == "timeout"
        assert cli(url, "job", "status", "--request-id", "timeout", code=3)["status"] == "paused"
        assert client.call("GET", "/generation/status")["jobs"]["queued"] == 1
        service.resume()
        assert cli(url, "job", "status", "--request-id", "timeout", "--wait")["done"] == 3
        assert cli(url, "export", "--project-id", pid, "--line-id", "other", code=1)["error"] == "invalid_selection"


def test_wrong_application_and_legacy_capabilities(monkeypatch, capsys):
    import io

    from app.cli import main
    from app.operations import Tools

    version = "0.8.0"
    seen = []

    def respond(self, request, timeout):
        seen.append(request.method)
        return io.BytesIO(json.dumps({"app_name": "GochamazeVox", "status": "ok", "version": version}).encode())

    monkeypatch.setattr("urllib.request.OpenerDirector.open", respond)
    args = ["generate", "--project-id", "p", "--filter", "all", "--takes", "1", "--json"]
    assert main(args) == 3
    assert json.loads(capsys.readouterr().out)["error"] == "wrong_application"
    version = "0.9.1"
    assert main(args) == 3
    assert json.loads(capsys.readouterr().out)["error"] == "unsupported_automation"
    import pytest

    from app.local_client import ToolError

    with pytest.raises(ToolError, match="unsupported_automation"):
        Tools(Client("http://127.0.0.1:8766")).generate({"project_id": "p", "request_id": "old"})
    assert set(seen) == {"GET"}


def test_disconnect_during_response_and_interrupted_watch(monkeypatch, capsys):
    import http.client
    import io

    from app.cli import main

    def broken(self, request, timeout):
        raise http.client.IncompleteRead(b"partial", 500)

    args = ["job", "status", "--request-id", "request-42", "--wait", "--json"]
    monkeypatch.setattr("urllib.request.OpenerDirector.open", broken)
    assert main(args) == 2
    output = json.loads(capsys.readouterr().out)
    assert output["request_id"] == "request-42" and output["error"] == "unavailable"

    def interrupt(self, request, timeout):
        assert request.method == "GET"
        if request.full_url.endswith("/health"):
            data = {"app_name": "GochamazeVox", "status": "ok", "version": "0.9.1"}
        elif request.full_url.endswith("/app/info"):
            data = {"automation": ["request_id"]}
        else:
            raise KeyboardInterrupt()
        return io.BytesIO(json.dumps(data).encode())

    monkeypatch.setattr("urllib.request.OpenerDirector.open", interrupt)
    assert main(args) == 130
    assert json.loads(capsys.readouterr().out) == {"status": "interrupted", "request_id": "request-42"}


def test_windows_launcher_without_environment(tmp_path):
    import shutil

    import pytest

    if sys.platform != "win32":
        pytest.skip("The launcher uses cmd.exe")
    destination = tmp_path / "日本語 のパス"
    destination.mkdir()
    launcher = shutil.copy(BACKEND.parent / "gochamazevox.cmd", destination)
    result = subprocess.run([launcher, "health", "--json"], cwd=destination, capture_output=True, timeout=15)
    assert result.returncode == 2 and result.stderr
    assert json.loads(result.stdout)["error"] == "setup_required"


def test_cli_empty_filter_and_empty_flag_values(tmp_path):
    with local_server(tmp_path / "empty_filter") as (url, _client, holder):
        pid, (line,) = setup_project(holder, [{}])
        preview_before = cli(url, "generate", "--project-id", pid, "--filter", "ungenerated", "--takes", "2", "--mode", "total", "--dry-run")
        assert preview_before["total"] == 2
        assert cli(url, "generate", "--project-id", pid, "--line-id", line, "--takes", "2", "--wait")["done"] == 2
        empty_preview = cli(url, "generate", "--project-id", pid, "--filter", "ungenerated", "--takes", "3", "--mode", "total", "--dry-run")
        assert empty_preview["status"] == "preview" and empty_preview["total"] == 0 and empty_preview["lines"] == []
        empty_skip = cli(url, "generate", "--project-id", pid, "--filter", "ungenerated", "--takes", "3", "--mode", "total")
        assert empty_skip["status"] == "skipped" and empty_skip["job_ids"] == []
        assert cli(url, "generate", "--project-id", pid, "--filter", "ungenerated", "--takes", "3", "--mode", "total",
                   "--preview-token", preview_before["preview_token"], code=3)["error"] == "preview_changed"
        assert cli(url, "generate", "--project-id", pid, "--filter", "ungenerated", "--takes", "0", "--dry-run", code=1)["error"] == "invalid_arguments"
        assert cli(url, "generate", "--project-id", pid, "--line-id", line, "--takes", "1", "--request-id", "", code=1)["error"] == "invalid_arguments"
        assert cli(url, "generate", "--project-id", pid, "--line-id", line, "--takes", "1", "--preview-token", "", code=1)["error"] == "invalid_arguments"


def test_cli_preview_matrix_preview_changed_and_url_isolation(tmp_path, monkeypatch):
    from app.cli import main

    # Block any fallback to default port 8766 when testing invalid/empty URL flags.
    def forbid_network(*_args, **_kwargs):
        raise AssertionError("unexpected HTTP call during empty URL validation")

    with monkeypatch.context() as scoped:
        scoped.setattr("urllib.request.OpenerDirector.open", forbid_network)
        for bad_args in (
            ["health", "--url", "", "--json"],
            ["health", "--url=", "--json"],
            ["health", "--url", "   ", "--json"],
            ["generate", "--project-id", "p", "--line-id", "l", "--takes", "1", "--request-id", "   ", "--json"],
            ["generate", "--project-id", "p", "--line-id", "l", "--takes", "1", "--preview-token", "   ", "--json"],
        ):
            assert main(bad_args) == 1

    # Two isolated mock servers: explicit --url must win over GOCHAMAZEVOX_URL with 0 jobs on the unselected server.
    with local_server(tmp_path / "srv_a") as (url_a, client_a, holder_a), \
            local_server(tmp_path / "srv_b") as (url_b, client_b, holder_b):
        pid_a, ids_a = setup_project(holder_a, [
            {"text": "既存0"},
            {"text": "既存2"},
            {"text": "待機2"},
            {"text": "生成中"},
            {"text": "未削除ボツ2"},
            {"text": "削除済みボツ2"},
            {"text": "対象外", "generate": 0},
        ])
        setup_project(holder_b, [{"text": "別サーバー"}])
        l_zero, l_two, l_queued, l_running, l_rej_kept, l_rej_del, l_disabled = ids_a

        # Populate synthetic states on server A.
        assert cli(url_a, "generate", "--project-id", pid_a, "--line-id", l_two, "--line-id", l_rej_kept,
                   "--line-id", l_rej_del, "--takes", "2", "--wait")["done"] == 6
        for lid in (l_rej_kept, l_rej_del):
            for tk in client_a.call("GET", f"/lines/{lid}/takes"):
                client_a.call("PATCH", f"/takes/{tk['id']}", {"rejected": True})
        client_a.call("POST", f"/lines/{l_rej_del}/takes/delete-rejected")
        assert cli(url_a, "generate", "--project-id", pid_a, "--line-id", l_running, "--takes", "1", "--wait")["done"] == 1
        client_a.call("POST", "/generation/pause")
        cli(url_a, "generate", "--project-id", pid_a, "--line-id", l_queued, "--takes", "2")
        rj = cli(url_a, "generate", "--project-id", pid_a, "--line-id", l_running, "--takes", "2")["job_ids"][0]
        with holder_a.app.state.container.db.transaction() as conn:
            conn.execute("UPDATE generation_jobs SET status='running', done_count=1 WHERE id=?", (rj,))

        jobs_before = len(client_a.call("GET", "/generation/jobs?active=false"))
        p_ungen = cli(url_a, "generate", "--project-id", pid_a, "--filter", "ungenerated", "--takes", "3", "--mode", "total", "--dry-run")
        p_all_t = cli(url_a, "generate", "--project-id", pid_a, "--filter", "all", "--takes", "3", "--mode", "total", "--dry-run")
        p_all_a = cli(url_a, "generate", "--project-id", pid_a, "--filter", "all", "--takes", "3", "--mode", "add", "--dry-run")
        assert len(client_a.call("GET", "/generation/jobs?active=false")) == jobs_before

        def by_id(pv):
            return {it["line_id"]: it for it in pv["lines"]}

        assert l_two not in by_id(p_ungen)
        assert by_id(p_all_t)[l_two]["add"] == 1 and by_id(p_all_a)[l_two]["add"] == 3
        assert by_id(p_ungen)[l_queued]["add"] == 1 and by_id(p_all_t)[l_running]["add"] == 1
        assert by_id(p_all_t)[l_rej_kept]["existing"] == 2 and by_id(p_all_t)[l_rej_kept]["rejected"] == 2
        assert by_id(p_all_t)[l_rej_kept]["adoptable"] == 0 and by_id(p_all_t)[l_rej_kept]["add"] == 1
        assert by_id(p_ungen)[l_rej_del]["add"] == 3
        assert by_id(p_all_t)[l_disabled]["add"] == 0

        # Release paused/synthetic jobs and test preview_changed -> job status/retry via CLI.
        with holder_a.app.state.container.db.transaction() as conn:
            conn.execute("UPDATE generation_jobs SET status='canceled' WHERE id=?", (rj,))
            conn.execute("UPDATE generation_jobs SET status='canceled' WHERE status='queued'")
        pv_pc = cli(url_a, "generate", "--project-id", pid_a, "--line-id", l_zero, "--takes", "2", "--mode", "total", "--dry-run")
        accepted = cli(url_a, "generate", "--project-id", pid_a, "--line-id", l_zero, "--takes", "2", "--mode", "total",
                       "--request-id", "cli-pc", "--preview-token", pv_pc["preview_token"])
        pc_job = accepted["job_ids"][0]
        client_a.call("PATCH", f"/lines/{l_zero}", {"reading": "かわったよみ"})
        client_a.call("POST", "/generation/resume")
        failed = cli(url_a, "job", "status", "--job-id", pc_job, "--wait", code=4)
        assert failed["jobs"][0]["error_code"] == "preview_changed"
        assert failed["jobs"][0]["can_retry"] is False
        retried = cli(url_a, "job", "retry", "--job-id", pc_job, code=3)
        assert retried["error"] == "preview_changed" and "--dry-run" in retried.get("hint", "")

        # Wrong project on same request_id -> request_conflict.
        other_pid, _ = setup_project(holder_a, [{}], with_character=False)
        assert cli(url_a, "generate", "--project-id", other_pid, "--line-id", l_zero, "--takes", "2", "--mode", "total",
                   "--request-id", "cli-pc", code=3)["error"] == "request_conflict"

        # Explicit --url=url_a with GOCHAMAZEVOX_URL=url_b: order goes only to server A, 0 jobs on server B.
        import os

        env_b = {**os.environ, "GOCHAMAZEVOX_URL": url_b}
        res = subprocess.run(
            [sys.executable, "-B", "-m", "app.cli", "generate", "--project-id", pid_a, "--line-id", l_zero,
             "--takes", "1", "--request-id", "url-prec", "--wait", "--url", url_a, "--json", "--quiet"],
            cwd=BACKEND, capture_output=True, encoding="utf-8", env=env_b, timeout=45,
        )
        assert res.returncode == 0, (res.stdout, res.stderr)
        assert json.loads(res.stdout)["done"] == 1
        assert client_b.call("GET", "/generation/jobs?active=false") == []

        # Response loss after server persisted request_id -> recover without duplicate jobs.
        jobs_count_before_loss = len(client_a.call("GET", "/generation/jobs?active=false"))
        pre_loss = cli(url_a, "generate", "--project-id", pid_a, "--line-id", l_zero, "--takes", "1", "--mode", "add", "--dry-run")
        # Server commits request_id, then client loses response and recovers via job status & idempotent replay.
        client_a.call("POST", "/generation/jobs", {
            "project_id": pid_a, "line_ids": [l_zero], "count": 1, "mode": "add", "location": "local",
            "request_id": "lost-reply", "preview_token": pre_loss["preview_token"],
        })
        recovered = cli(url_a, "job", "status", "--request-id", "lost-reply", "--wait")
        assert recovered["status"] == "done" and recovered["done"] == 1
        replayed = cli(url_a, "generate", "--project-id", pid_a, "--line-id", l_zero, "--takes", "1", "--mode", "add",
                       "--request-id", "lost-reply", "--wait")
        assert replayed["reconnected"] is True and replayed["done"] == 1
        assert len(client_a.call("GET", "/generation/jobs?active=false")) == jobs_count_before_loss + 1


def _stdio_production_export(url: str, data_dir: Path, project_id: str, line_ids: list[str], *, approve: bool):
    proc = subprocess.Popen(
        [sys.executable, str(BACKEND / "mcp_server.py"), "--url", url, "--expect-data-dir", str(data_dir), "--production"],
        cwd=BACKEND, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        encoding="utf-8", text=True,
    )
    assert proc.stdin is not None and proc.stdout is not None

    def send(msg: dict):
        proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
        proc.stdin.flush()

    def recv() -> dict:
        line = proc.stdout.readline()
        assert line, proc.stderr.read() if proc.stderr else ""
        return json.loads(line)

    try:
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
              "params": {"protocolVersion": "2025-06-18", "capabilities": {"elicitation": {}}}})
        assert recv()["id"] == 1
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
              "params": {"name": "get_app_info", "arguments": {}}})
        info_reply = recv()
        assert info_reply["id"] == 2 and not info_reply["result"]["isError"]
        send({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
              "params": {"name": "prepare_export", "arguments": {"project_id": project_id, "line_ids": line_ids}}})
        prep_reply = recv()
        assert prep_reply["id"] == 3 and not prep_reply["result"]["isError"]
        prep_body = json.loads(prep_reply["result"]["content"][0]["text"])
        send({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
              "params": {"name": "apply_production", "arguments": {"review_id": prep_body["review_id"]}}})
        challenge = recv()
        assert challenge["method"] == "elicitation/create"
        prompt_message = challenge["params"]["message"]
        if approve:
            send({"jsonrpc": "2.0", "id": challenge["id"],
                  "result": {"action": "accept", "content": {"approve": True}}})
        else:
            send({"jsonrpc": "2.0", "id": challenge["id"], "result": {"action": "decline"}})
        apply_reply = recv()
        assert apply_reply["id"] == 4
        return prep_body, prompt_message, apply_reply["result"]["isError"], json.loads(apply_reply["result"]["content"][0]["text"])
    finally:
        proc.stdin.close()
        proc.wait(timeout=15)


def test_production_mcp_and_cli_selected_export_parity(tmp_path):
    import runpy

    data = tmp_path / "parity data"
    with local_server(data) as (url, client, holder):
        pid, ids = setup_project(holder, [
            {"text": "1行目"},
            {"text": "2行目未採用"},
            {"text": "3行目採用非選択"},
            {"text": "4行目"},
            {"text": "5行目対象外", "generate": 0},
        ])
        assert cli(url, "generate", "--project-id", pid, "--line-id", ids[0], "--line-id", ids[2],
                   "--line-id", ids[3], "--takes", "1", "--wait")["done"] == 3
        for idx in (0, 2, 3):
            tk = client.call("GET", f"/lines/{ids[idx]}/takes")[0]
            client.call("POST", f"/lines/{ids[idx]}/adopt", {"take_id": tk["id"]})

        # Pass line_ids in reversed order with unadopted + disabled mixed in.
        requested = [ids[3], ids[0], ids[1], ids[4]]

        # 1. Production MCP decline writes nothing.
        prep, msg, is_err, declined = _stdio_production_export(url, data, pid, requested, approve=False)
        assert prep["changes"]["scope"] == "selected" and prep["changes"]["audio_count"] == 2
        assert "指定 4セリフのうち採用済み音声 2セリフ（出力対象外 2セリフ）" in msg
        assert is_err and declined["error"] == "approval_declined"
        assert not list((data / "exports").rglob("*.wav"))

        # 2. Production MCP approve -> selected WAV export.
        _, _, is_err, mcp_receipt = _stdio_production_export(url, data, pid, requested, approve=True)
        assert not is_err and mcp_receipt["audio_count"] == 2

        # 3. CLI selected export with equivalent WAV-only options -> must match MCP on target, order, count, SHA-256 and manifests.
        cli_args = [
            "export", "--project-id", pid, "--expect-data-dir", str(data),
            "--no-combined-wav", "--no-combined-srt", "--no-per-line-srt",
        ]
        for lid in requested:
            cli_args.extend(["--line-id", lid])
        cli_preview = cli(url, *cli_args, "--dry-run")
        assert cli_preview["audio_count"] == 2 and cli_preview["unadopted_count"] == 1
        cli_receipt = cli(url, *cli_args)

        assert mcp_receipt["audio_count"] == cli_receipt["audio_count"] == 2
        assert mcp_receipt["verification"]["items"] == cli_receipt["verification"]["items"]
        assert [it["line_id"] for it in mcp_receipt["verification"]["items"]] == [ids[0], ids[3]]

        mcp_dir, cli_dir = Path(mcp_receipt["folder"]), Path(cli_receipt["folder"])
        mcp_manifest = json.loads((mcp_dir / "manifest.json").read_text(encoding="utf-8"))
        cli_manifest = json.loads((cli_dir / "manifest.json").read_text(encoding="utf-8"))
        assert mcp_manifest["lines"] == cli_manifest["lines"]
        assert [row["order"] for row in mcp_manifest["lines"]] == [1, 2, 4]
        assert (mcp_dir / "manifest.csv").read_bytes() == (cli_dir / "manifest.csv").read_bytes()

        all_lines = client.call("GET", f"/projects/{pid}/lines")["lines"]
        verifier = Path(__file__).parents[2] / "skills/gochamazevox-operation-guide/scripts/verify_export.py"
        if verifier.is_file():
            verify_fn = runpy.run_path(str(verifier))["verify"]
            for receipt in (mcp_receipt, cli_receipt):
                report = verify_fn(receipt, lines=all_lines)
                assert report["verified"] and report["snapshot_checked"] and report["adopted"] == 2
