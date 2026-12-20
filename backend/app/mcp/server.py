"""GochamazeVox MCP stdio adapter. See docs/MCP.md and the automation decision in docs/DECISIONS.md.

Line-delimited JSON-RPC on stdin/stdout. Each tool delegates to the shared local operations
client. The running application owns previews, reviewed edits, generation and export.
There are no tools for deletion, backup, restore, source writeback or global queue controls.
"""
from __future__ import annotations

import json
import os
import sys
from typing import Any

from app import __version__
from app.local_client import DEFAULT_URL, URL_ENV, AppUnavailable, Client, ToolError
from app.mcp import production
from app.operations import Tools

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
INSTRUCTIONS = (
    "GochamazeVox は、動画の台本のセリフごとに Irodori-TTS v5 で音声（テイク）を作り、聞き比べて採用し、書き出すアプリです。"
    "言葉：台本の1行は「セリフ」、生成した1本の音声は「テイク」、台本の表（Google スプレッドシート・Excel・CSV）は「元の台本」、"
    "話す人は「話者」、参照音声のまとまりは「参照音声グループ」。"
    "このアプリが起動している時だけ使えます。消す・復元する操作はできません（人が画面で行います）。"
    "元の台本からの更新は、先に preview_update_from_source の結果を人に見せ、了承を得てから apply_update_from_source を呼んでください。"
    "利用機能は get_app_info で確認。preview_generation の後に generate へ依頼IDを渡し、list_jobs で対象を追跡します。generation_status は全体の状況です。"
)


READ_ONLY_TOOLS = frozenset({
    "get_app_info", "list_projects", "get_project", "list_lines", "get_line", "list_takes",
    "preview_reading", "preview_generation", "preview_export_audio", "list_jobs", "get_job",
})


class Server:
    def __init__(self, tools: Tools, *, read_only: bool = False) -> None:
        self.tools = tools
        self.read_only = read_only

    def handle(self, message: dict[str, Any]) -> dict[str, Any] | None:
        method, msg_id = message.get("method"), message.get("id")
        if msg_id is None:  # a notification (initialized, cancelled, ...): nothing to answer
            return None
        try:
            if method == "initialize":
                asked = (message.get("params") or {}).get("protocolVersion")
                producing = isinstance(self.tools, production.Production)
                if producing:
                    caps = message["params"].get("capabilities", {})
                    self.tools.enabled = isinstance(caps.get("elicitation"), dict)
                result: Any = {
                    "protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "gochamazevox", "version": __version__},
                    "instructions": (
                        production.INSTRUCTIONS if producing else
                        "GochamazeVox 照会・見積もり専用。最初に get_app_info でポートと保存先の照合結果を確認。"
                        "生成・変更・書き出しは実行できません。別の接続や CLI で代行しないでください。"
                        if self.read_only else INSTRUCTIONS
                    ),
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": [spec for spec in self.tools.specs
                                    if not self.read_only or spec["name"] in READ_ONLY_TOOLS]}
            elif method == "tools/call":
                result = self._call(message.get("params") or {})
            else:
                return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}
        except Exception:  # noqa: BLE001 - keep unexpected details out of the protocol
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32603, "message": "Internal error"}}
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    def _call(self, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        if self.read_only and (not isinstance(name, str) or name not in READ_ONLY_TOOLS):
            return _text({"error": "read_only"}, error=True)
        handler = self.tools.handlers.get(name)
        if handler is None:
            return _text({"error": f"unknown tool: {name}"}, error=True)
        try:
            value = handler(params.get("arguments") or {})
            if name == "get_app_info" and self.read_only:
                value["read_only"] = True
            return _text(value, compact=name == "get_request_summary")
        except ToolError as error:
            return _text(error.payload, error=True)
        except AppUnavailable as error:
            return _text({"error": "GochamazeVox が起動していないか、つながりません。アプリを起動してから、もう一度試してください。",
                          "detail": str(error)}, error=True)
        except (KeyError, TypeError, ValueError):
            return _text({"error": "invalid arguments"}, error=True)


def _text(value: Any, *, error: bool = False, compact: bool = False) -> dict[str, Any]:
    body = (json.dumps(value, ensure_ascii=False, separators=(",", ":"))
            if compact else json.dumps(value, ensure_ascii=False, indent=1))
    return {"content": [{"type": "text", "text": body}], "isError": error}


def serve(stdin: Any = None, stdout: Any = None, base_url: str | None = None, *,
          expect_data_dir: str | None = None, read_only: bool = False, production_mode: bool = False) -> None:
    if production_mode and read_only:
        raise ValueError("Conflicting modes")
    if (production_mode or read_only or expect_data_dir is not None) and not (base_url and expect_data_dir):
        raise ValueError("Guarded mode requires an explicit URL and expected data directory")
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for stream in (stdin, stdout):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", newline="\n")
    url = (os.environ.get(URL_ENV) or DEFAULT_URL) if base_url is None else base_url
    server = Server(Tools(Client(url, expect_data_dir=expect_data_dir)), read_only=read_only)
    if production_mode:
        server.tools = production.Production(server.tools, READ_ONLY_TOOLS,
                                             lambda message: production.confirm(stdin, stdout, message))
    for raw in stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            message = json.loads(raw)
        except ValueError:
            reply: dict[str, Any] | None = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            reply = server.handle(message) if isinstance(message, dict) else None
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            stdout.flush()
