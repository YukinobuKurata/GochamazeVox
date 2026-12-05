"""Tests for job lookup/filter API, GochamazeVoxClient, CLI, and stdio MCP server (GPU-free)."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.agent.cli import run_cli
from app.agent.client import GochamazeVoxClient, ServerNotRunningError
from app.agent.mcp_server import create_mcp_server
from app.core.config import AppPaths
from app.engines.mock_engine import MockTTSEngineAdapter
from app.main import create_app

EXPECTED_MCP_TOOLS = {
    "health",
    "diagnostics",
    "list_characters",
    "quick_synthesize",
    "list_projects",
    "create_project",
    "add_dialogues",
    "generate_and_wait",
    "list_takes",
    "adopt_take",
    "export_audio",
    "preview_dictionary",
    "add_dictionary_entry",
}


def _make_test_client(tmp_path: Path, *, start_worker: bool = True) -> TestClient:
    repo_root = Path(__file__).resolve().parents[2]
    paths = AppPaths(repo_root=repo_root, user_data_dir=tmp_path / "ud")
    paths.ensure_directories()
    app = create_app(
        paths=paths,
        engine_override=MockTTSEngineAdapter(),
        start_worker=start_worker,
    )
    return TestClient(app)


def test_job_get_and_filter_endpoints(tmp_path: Path) -> None:
    with _make_test_client(tmp_path, start_worker=False) as tc:
        ch = tc.post(
            "/api/v1/characters",
            json={"slug": "alice", "name": "Alice", "create_default_preset": True},
        ).json()
        p1 = tc.post("/api/v1/projects", json={"name": "P1"}).json()
        p2 = tc.post("/api/v1/projects", json={"name": "P2"}).json()

        d1 = tc.post(
            f"/api/v1/projects/{p1['id']}/dialogues",
            json={"text": "一番目のセリフ", "character_ids": [ch["id"]]},
        ).json()
        d2 = tc.post(
            f"/api/v1/projects/{p2['id']}/dialogues",
            json={"text": "二番目のセリフ", "character_ids": [ch["id"]]},
        ).json()
        dc1 = d1["assignments"][0]["id"]
        dc2 = d2["assignments"][0]["id"]

        e1 = tc.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc1]}).json()
        e2 = tc.post("/api/v1/jobs/enqueue", json={"dialogue_character_ids": [dc2]}).json()
        j1 = e1["enqueued"][0]["id"]
        j2 = e2["enqueued"][0]["id"]

        # GET /jobs/{job_id}
        r_one = tc.get(f"/api/v1/jobs/{j1}")
        assert r_one.status_code == 200
        assert r_one.json()["id"] == j1
        assert r_one.json()["project_id"] == p1["id"]

        r_missing = tc.get("/api/v1/jobs/non-existent-job-id")
        assert r_missing.status_code == 404

        # Filter by comma-separated job_ids
        r_ids = tc.get(f"/api/v1/jobs?job_ids={j1},{j2}")
        assert r_ids.status_code == 200
        assert {j["id"] for j in r_ids.json()["jobs"]} == {j1, j2}

        r_single = tc.get(f"/api/v1/jobs?job_ids={j2}")
        assert r_single.status_code == 200
        assert [j["id"] for j in r_single.json()["jobs"]] == [j2]

        # Filter by project_id and status
        r_proj = tc.get(f"/api/v1/jobs?project_id={p1['id']}&status=queued")
        assert r_proj.status_code == 200
        assert [j["id"] for j in r_proj.json()["jobs"]] == [j1]

        r_done = tc.get(f"/api/v1/jobs?project_id={p1['id']}&status=completed")
        assert r_done.status_code == 200
        assert r_done.json()["jobs"] == []


def test_agent_client_full_workflow_13_operations(tmp_path: Path) -> None:
    with _make_test_client(tmp_path, start_worker=True) as tc:
        # Seed one character
        tc.post(
            "/api/v1/characters",
            json={"slug": "speaker_a", "name": "Speaker A", "create_default_preset": True},
        )
        client = GochamazeVoxClient(client=tc)

        # 1. health & 2. diagnostics & 3. list_characters
        h = client.health()
        assert h["status"] == "ok"

        diag = client.diagnostics(probe_worker=False)
        assert "known_models" in diag
        assert len(diag["style_emojis"]) >= 40

        chars = client.list_characters()
        assert any(c["slug"] == "speaker_a" for c in chars)

        # 4. quick_synthesize (with character_slug resolution)
        q = client.quick_synthesize(
            text="クイック生成テスト",
            caption="明るい声",
            character_slug="speaker_a",
        )
        assert q["is_mock"] is True
        assert Path(q["record"]["file_path"]).is_file()

        # 5. create_project & 6. list_projects
        proj = client.create_project(name="Agent E2E", project_type="video_script")
        projects = client.list_projects()
        assert any(p["id"] == proj["id"] for p in projects)

        # 12. preview_dictionary & 13. add_dictionary_entry
        added_entry = client.add_dictionary_entry(
            surface="鏡板",
            reading="かがみいた",
            category="用語",
            notes="テスト登録",
        )
        assert added_entry["surface"] == "鏡板"
        assert "impact_summary" in added_entry

        prev = client.preview_dictionary(
            text="鏡板の説明です",
            project_id=proj["id"],
            character_slug="speaker_a",
        )
        assert "かがみいた" in prev["resolved_text"]

        # 7. add_dialogues (both slug-resolved and unassigned fallback)
        bulk = client.add_dialogues(
            project_id=proj["id"],
            items=[
                {"external_id": "0001", "text": "鏡板の解説をします。", "character_slugs": ["speaker_a"]},
                {"external_id": "0002", "text": "キャラ未指定のセリフです。", "caption": "落ち着いた声"},
            ],
        )
        assert bulk["count"] == 2
        assert len(bulk["dialogue_character_ids"]) == 2
        dc_ids = bulk["dialogue_character_ids"]

        # 8. generate_and_wait
        gen = client.generate_and_wait(
            dialogue_character_ids=dc_ids,
            num_candidates=1,
            order_strategy="optimize_model_lora",
            timeout_sec=30.0,
            poll_interval_sec=0.05,
        )
        assert gen["completed_count"] == 2
        assert gen["failed_count"] == 0
        assert len(gen["job_ids"]) == 2

        # 9. list_takes & 10. adopt_take
        for dc_id in dc_ids:
            takes = client.list_takes(dialogue_character_id=dc_id)
            assert len(takes) == 1
            assert Path(takes[0]["file_path"]).is_file()
            adopted = client.adopt_take(dialogue_character_id=dc_id, take_id=takes[0]["id"])
            assert adopted["selected_audio_id"] == takes[0]["id"]

        # 11. export_audio
        export_dir = tmp_path / "exported_out"
        exported = client.export_audio(
            project_id=proj["id"],
            selection_mode="adopted_only",
            output_dir=str(export_dir),
            include_json_manifest=True,
            include_csv_manifest=True,
        )
        assert exported["verified"] is True
        assert exported["exported_count"] == 2
        assert (export_dir / "manifest.json").is_file()
        assert (export_dir / "manifest.csv").is_file()


def test_server_not_running_returns_structured_error_without_autostart() -> None:
    def _fail_connect(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    transport = httpx.MockTransport(_fail_connect)
    with GochamazeVoxClient(base_url="http://127.0.0.1:19999", transport=transport) as client:
        with pytest.raises(ServerNotRunningError) as exc_info:
            client.health()
        err = exc_info.value.to_dict()
        assert err["code"] == "SERVER_NOT_RUNNING"
        assert "start.ps1" in err["hint"]

        code, payload = run_cli(["health"], client=client)
        assert code == 2
        assert payload["ok"] is False
        assert payload["error"]["code"] == "SERVER_NOT_RUNNING"


def test_cli_json_output_and_items_file(tmp_path: Path) -> None:
    with _make_test_client(tmp_path, start_worker=False) as tc:
        client = GochamazeVoxClient(client=tc)

        code, res = run_cli(["health"], client=client)
        assert code == 0
        assert res["ok"] is True
        assert res["data"]["status"] == "ok"

        code, proj_res = run_cli(["create-project", "--name", "CLI プロジェクト"], client=client)
        assert code == 0
        proj_id = proj_res["data"]["id"]

        items_path = tmp_path / "lines.json"
        items_path.write_text(
            json.dumps([{"text": "日本語ファイル読込テスト"}], ensure_ascii=False),
            encoding="utf-8",
        )
        code, add_res = run_cli(
            ["add-dialogues", "--project-id", proj_id, "--items-file", str(items_path)],
            client=client,
        )
        assert code == 0
        assert add_res["data"]["count"] == 1
        assert len(add_res["data"]["dialogue_character_ids"]) == 1

        # Unknown slug -> exit code 1
        code, err_res = run_cli(
            ["quick-synthesize", "--text", "テスト", "--character-slug", "no_such_char"],
            client=client,
        )
        assert code == 1
        assert err_res["ok"] is False
        assert err_res["error"]["code"] == "CHARACTER_NOT_FOUND"


def test_mcp_server_registers_only_safe_13_tools_and_executes(tmp_path: Path) -> None:
    with _make_test_client(tmp_path, start_worker=False) as tc:
        client = GochamazeVoxClient(client=tc)
        mcp = create_mcp_server(client=client)

        tools = asyncio.run(mcp.list_tools())
        tool_names = {t.name for t in tools}
        assert tool_names == EXPECTED_MCP_TOOLS

        # Guarantee no blocking GUI or destructive backup restore tools leak in
        forbidden_tokens = ("native", "json_dialog", "open_folder", "restore", "delete_project")
        for name in tool_names:
            for tok in forbidden_tokens:
                assert tok not in name, f"Unexpected unsafe tool exposed: {name}"

        # Invoke health tool through MCP
        raw_content: Any = asyncio.run(mcp.call_tool("health", {}))
        text_blocks = raw_content[0] if isinstance(raw_content, tuple) else raw_content
        parsed = json.loads(text_blocks[0].text)
        assert parsed["ok"] is True
        assert parsed["data"]["status"] == "ok"
