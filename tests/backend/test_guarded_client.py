"""A restricted registration must stay pinned even when the listener changes."""
import io
import json

import pytest
from test_cli import cli, local_server
from test_mcp import rpc, tool

from app.cli import parse
from app.local_client import Client, supported_version
from app.mcp.server import Server, Tools, serve


@pytest.mark.parametrize("version", ["0.9.1", "0.10.0", "0.10.1", "0.11.0", "0.12.0", "0.12.13"])
def test_read_only_and_pinning(tmp_path, monkeypatch, version):
    client = Client("http://127.0.0.1:18080", expect_data_dir=str(tmp_path))
    calls = []
    info = dict(app_name="GochamazeVox", version=version, schema_version=9,
                data_dir=str(tmp_path), automation=["generation_preview"])

    def respond(method, path, body=None):
        calls.append((method, path))
        if path == "/health":
            return dict(info, status="ok")
        if path == "/app/info":
            return info
        return []

    monkeypatch.setattr(client, "_request", respond)
    server = Server(Tools(client), read_only=True)
    names = {s["name"] for s in rpc(server, "tools/list")["result"]["tools"]}
    assert names == {"get_app_info", "list_projects", "get_project", "list_lines", "get_line",
                     "list_takes", "preview_reading", "preview_generation", "preview_export_audio",
                     "list_jobs", "get_job"}
    for name in (set(server.tools.handlers) - names) | {"future_write"}:
        assert tool(server, name) == ({"error": "read_only"}, True)
    assert calls == []
    verified, failed = tool(server, "get_app_info")
    assert not failed and verified["read_only"] and verified["port"] == 18080
    assert verified["data_dir_verified"] and str(tmp_path) not in str(verified)
    assert tool(server, "list_projects") == ([], False)
    assert calls[-1] == ("GET", "/projects")
    other = tmp_path / "trial"
    other.mkdir()
    for change in ({"data_dir": str(other)}, {"data_dir": ""}, {"data_dir": None},
                   {"app_name": "other"}, {"version": "0.8.5"}, {"version": "0.13.0"}, {"schema_version": 8}):
        original = info.copy()
        info.update(change)
        calls.clear()
        for name, args in (("list_projects", {}), ("preview_generation", {
            "project_id": "p", "line_ids": ["l"], "count": 3,
        })):
            error, failed = tool(server, name, **args)
            assert failed and error["error"] == "wrong_data_directory"
        assert calls == [("GET", "/health"), ("GET", "/app/info")] * 2
        info.update(original)


@pytest.mark.parametrize("bad", ["", " ", ".", "relative"])
def test_bad_expected_directory(bad):
    with pytest.raises(ValueError):
        Client("http://127.0.0.1:18080", expect_data_dir=bad)


@pytest.mark.parametrize(("version", "accepted"), [
    ("0.9.0", True), ("0.10.12", True), ("0.8.5", False), ("0.11.0", True), ("0.12.0", True), ("0.12.01", False), ("0.13.0", False), ("1.0.0", False),
    ("0.10", False), ("0.9.any", False), ("0.10.00", False), ("0.10.0-dev", False), (" 0.10.0", False),
    (None, False),
])
def test_supported_version(version, accepted):
    assert supported_version(version) is accepted


def test_no_implicit_server(tmp_path):
    with pytest.raises(ValueError):
        serve(io.StringIO(), io.StringIO(), read_only=True)
    with pytest.raises(ValueError):
        serve(io.StringIO(), io.StringIO(), expect_data_dir=str(tmp_path))
    with pytest.raises(ValueError):
        parse(["health", "--expect-data-dir", str(tmp_path)])


def test_live_guarded_adapters(tmp_path):
    data = tmp_path / "確認用 データ"
    with local_server(data) as (url, _, _):
        info = cli(url, "health", "--expect-data-dir", str(data))
        assert info["version"] == "0.12.0"
        assert info["data_dir_verified"] and info["port"] == int(url.rsplit(":", 1)[1])
        assert cli(url, "project", "list", "--expect-data-dir", str(tmp_path), code=3)["error"] == "wrong_data_directory"
        request = {"method": "tools/call", "id": 1, "params": {"name": "get_app_info"}}
        stdout = io.StringIO()
        serve(io.StringIO(json.dumps(request)), stdout, url, expect_data_dir=str(data), read_only=True)
        content = json.loads(stdout.getvalue())["result"]["content"]
        assert json.loads(content[0]["text"]) == dict(info, read_only=True)
