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


def tool(server, name, **arguments):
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
