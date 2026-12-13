"""MCP server (decisions 14-1 to 14-5, docs/STAGE6.md CO-2)."""
from __future__ import annotations

import io
import json

from app.mcp.server import Client, Server, ToolError, Tools, serve
from app.services.repo import create_project


class AppThroughTestClient(Client):
    """The MCP tools call the app's HTTP API; in tests that API is the TestClient."""

    def __init__(self, client) -> None:
        self.client = client

    def call(self, method, path, body=None):
        response = self.client.request(method, "/api/v1" + path, json=body)
        if response.status_code >= 400:
            raise ToolError({"status": response.status_code, "error": response.json()})
        return response.json() if response.content else None


def rpc(server, method, params=None, msg_id=1):
    return server.handle({"jsonrpc": "2.0", "id": msg_id, "method": method, "params": params or {}})


def tool(server, name, /, **arguments):
    result = rpc(server, "tools/call", {"name": name, "arguments": arguments})["result"]
    return json.loads(result["content"][0]["text"]), result["isError"]


def test_initialize_and_tools_are_limited_to_safe_actions(client):
    server = Server(Tools(AppThroughTestClient(client)))
    init = rpc(server, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t"}})
    assert init["result"]["protocolVersion"] == "2025-06-18"
    assert "セリフ" in init["result"]["instructions"]
    assert server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    names = {t["name"] for t in rpc(server, "tools/list")["result"]["tools"]}
    assert names == {
        "create_project", "add_lines", "update_lines", "set_source", "reject_take",
        "preview_reading", "list_dictionary_entries", "add_dictionary_entry",
        "preview_generation", "get_request", "retry_job", "cancel_job",
        "get_app_info", "get_project", "get_line", "get_take", "list_speakers", "get_speaker", "list_jobs", "get_job",
        "list_projects", "list_lines", "list_takes", "preview_update_from_source", "apply_update_from_source",
        "generate", "generation_status", "rate_take", "adopt_take", "preview_export_audio", "export_audio",
    }
    assert not any(word in name for name in names for word in ("delete", "remove", "restore", "backup"))
    assert rpc(server, "resources/list")["error"]["code"] == -32601


def test_tools_go_through_the_app_api(client):
    with client.app.state.container.db.transaction() as conn:
        project = create_project(conn, "朝の公園")
    server = Server(Tools(AppThroughTestClient(client)))
    projects, error = tool(server, "list_projects")
    assert not error and projects[0]["name"] == "朝の公園"
    client.post(f"/api/v1/projects/{project['id']}/lines", json={"text": "おはよう", "speaker": "あおい"}).raise_for_status()
    lines, _ = tool(server, "list_lines", project_id=project["id"], filter="ungenerated")
    assert [line["text"] for line in lines] == ["おはよう"]
    preview, error = tool(server, "preview_export_audio", project_id=project["id"])
    assert not error and preview["audio_count"] == 0 and preview["unadopted_count"] == 1
    status, error = tool(server, "generation_status")
    assert not error
    # The app's own checks apply: a bad rating comes back as the app's error, not a crash.
    bad, error = tool(server, "rate_take", take_id="missing", rating=9)
    assert error and bad["status"] in (404, 422)
    invalid, error = tool(server, "list_takes", line_id="../x")
    assert error and invalid == {"error": "invalid id"}


def test_stdio_loop_and_app_not_running():
    stdin = io.StringIO(
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}) + "\n"
        + "not json\n"
        + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "list_projects"}}) + "\n"
    )
    stdout = io.StringIO()
    serve(stdin, stdout, base_url="http://127.0.0.1:9")  # nothing listens on port 9
    replies = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert replies[0] == {"jsonrpc": "2.0", "id": 1, "result": {}}
    assert replies[1]["error"]["code"] == -32700
    result = replies[2]["result"]
    assert result["isError"] and "起動していない" in result["content"][0]["text"]


def test_mcp_launcher_rejects_bad_url_flags(tmp_path, monkeypatch):
    import os
    import subprocess
    import sys
    from pathlib import Path

    import pytest
    from test_cli import local_server

    launcher = Path(__file__).resolve().parents[2] / "backend" / "mcp_server.py"
    env = {**os.environ, "GOCHAMAZEVOX_URL": "http://127.0.0.1:9"}
    ping = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}) + "\n"
    for extra in (["--url="], ["--url", ""], ["--url=http://invalid"], ["--url"], ["--unknown"]):
        res = subprocess.run([sys.executable, "-B", str(launcher), *extra], input=ping, capture_output=True, encoding="utf-8", env=env)
        assert res.returncode != 0 and not res.stdout.strip(), (extra, res.stdout, res.stderr)
    monkeypatch.setenv("GOCHAMAZEVOX_URL", "http://127.0.0.1:9")
    with pytest.raises(ValueError, match="127\\.0\\.0\\.1"):
        serve(io.StringIO(ping), io.StringIO(), base_url="")
    with local_server(tmp_path / "mcp_url_precedence") as (url, _client, _holder):
        calls = "\n".join([
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "get_app_info", "arguments": {}}}),
        ]) + "\n"
        res = subprocess.run(
            [sys.executable, "-B", str(launcher), f"--url={url}"],
            input=calls, capture_output=True, encoding="utf-8", env=env, timeout=30,
        )
        assert res.returncode == 0, res.stderr
        replies = [json.loads(line) for line in res.stdout.splitlines()]
        info_res = replies[1]["result"]
        assert not info_res["isError"], info_res
        info = json.loads(info_res["content"][0]["text"])
        assert info["app_name"] == "GochamazeVox" and "request_id" in info["automation"]


def test_mcp_url_isolation_and_empty_tokens_rejected(tmp_path):
    import os
    import subprocess
    import sys
    from pathlib import Path

    from test_cli import local_server
    from test_generation import setup_project

    launcher = Path(__file__).resolve().parents[2] / "backend" / "mcp_server.py"
    with local_server(tmp_path / "mcp_a") as (url_a, client_a, holder_a), \
            local_server(tmp_path / "mcp_b") as (url_b, client_b, holder_b):
        pid_a, (line_a,) = setup_project(holder_a, [{"text": "Aのセリフ"}])
        setup_project(holder_b, [{"text": "Bのセリフ"}])
        env = {**os.environ, "GOCHAMAZEVOX_URL": url_b}
        preview = client_a.call("POST", "/generation/preview", {
            "project_id": pid_a, "line_ids": [line_a], "count": 1, "mode": "total", "location": "local",
        })
        calls = "\n".join([
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
                "name": "generate",
                "arguments": {"project_id": pid_a, "line_ids": [line_a], "count": 1, "request_id": ""},
            }}),
            json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
                "name": "generate",
                "arguments": {"project_id": pid_a, "line_ids": [line_a], "count": 1, "preview_token": ""},
            }}),
            json.dumps({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {
                "name": "generate",
                "arguments": {
                    "project_id": pid_a, "line_ids": [line_a], "count": 1, "mode": "total",
                    "request_id": "mcp-iso", "preview_token": preview["preview_token"],
                },
            }}),
        ]) + "\n"
        res = subprocess.run(
            [sys.executable, "-B", str(launcher), f"--url={url_a}"],
            input=calls, capture_output=True, encoding="utf-8", env=env, timeout=30,
        )
        assert res.returncode == 0, res.stderr
        replies = [json.loads(line) for line in res.stdout.splitlines()]
        assert replies[1]["result"]["isError"] is True
        assert json.loads(replies[1]["result"]["content"][0]["text"])["error"] == "invalid_arguments"
        assert replies[2]["result"]["isError"] is True
        assert json.loads(replies[2]["result"]["content"][0]["text"])["error"] == "invalid_arguments"
        assert replies[3]["result"]["isError"] is False
        assert len(client_a.call("GET", "/generation/jobs?active=false")) == 1
        assert client_b.call("GET", "/generation/jobs?active=false") == []
