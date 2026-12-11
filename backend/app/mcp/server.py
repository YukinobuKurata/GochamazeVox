"""MCP server for GochamazeVox (decisions 14-1 to 14-5, docs/STAGE6.md CO-2, docs/MCP.md).

An AI app (Claude Code and others) starts this as a separate program and talks to it over stdin/stdout
(MCP stdio transport: one JSON-RPC 2.0 message per line). Every tool calls the running app's own HTTP
API on 127.0.0.1, so the AI goes through exactly the same rules and checks as the screen (14-2). There is
no MCP-only logic.

What the AI may do (14-3): look, update from the source script after showing the preview, generate
(request -> job numbers -> check later, 14-4), rate and adopt, export. It may not delete or restore:
no tool calls a DELETE route, the backup routes, or the diagnostics cleanup.

Standard library only, so it adds no dependency.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from app import __version__

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
DEFAULT_URL = "http://127.0.0.1:8766"
URL_ENV = "GOCHAMAZEVOX_URL"
TIMEOUT_SEC = 120

INSTRUCTIONS = (
    "GochamazeVox 0.9 は、動画の台本のセリフごとに Irodori-TTS v5 で音声（テイク）を作り、聞き比べて採用し、書き出すアプリです。"
    "言葉：台本の1行は「セリフ」、生成した1本の音声は「テイク」、台本の表（Google スプレッドシート・Excel・CSV）は「元の台本」、"
    "話す人は「話者」、参照音声のまとまりは「参照音声グループ」。"
    "このアプリが起動している時だけ使えます。消す・復元する操作はできません（人が画面で行います）。"
    "元の台本からの更新は、先に preview_update_from_source の結果を人に見せ、了承を得てから apply_update_from_source を呼んでください。"
    "生成は generate で頼むと仕事の番号が返ります。終わったかは generation_status で後から確かめてください。"
)


class AppUnavailable(RuntimeError):
    pass


class Client:
    def __init__(self, base_url: str) -> None:
        self.base = base_url.rstrip("/") + "/api/v1"

    def call(self, method: str, path: str, body: Any = None) -> Any:
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(self.base + path, data=data, method=method)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SEC) as response:  # noqa: S310 - fixed loopback URL
                raw = response.read()
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            try:
                parsed: Any = json.loads(detail)
            except ValueError:
                parsed = detail
            raise ToolError({"status": error.code, "error": parsed}) from None
        except (urllib.error.URLError, OSError) as error:
            raise AppUnavailable(str(error)) from None
        return json.loads(raw) if raw else None


class ToolError(Exception):
    def __init__(self, payload: Any) -> None:
        super().__init__(json.dumps(payload, ensure_ascii=False))
        self.payload = payload


def _schema(properties: dict[str, Any] | None = None, required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": properties or {}, "required": required or [], "additionalProperties": False}


_STR = {"type": "string"}
_IDS = {"type": "array", "items": {"type": "string"}, "minItems": 1}
_EXPORT_OPTIONS = {
    "scope": {"type": "string", "enum": ["all", "selected"], "description": "all＝採用済みのすべて、selected＝line_ids のセリフだけ"},
    "line_ids": {"type": "array", "items": {"type": "string"}, "description": "scope が selected の時のセリフの id"},
    "combined_srt": {"type": "boolean", "description": "通しの字幕（SRT）も書き出す"},
    "combined_wav": {"type": "boolean", "description": "通しの音声（WAV）も書き出す"},
    "gap_sec": {"type": "number", "minimum": 0, "description": "セリフの間（秒）"},
    "speaker_names": {"type": "boolean", "description": "字幕に話者の名前を付ける"},
    "per_line_srt": {"type": "boolean", "description": "セリフごとの字幕（SRT）も書き出す"},
}
_LINE_KEYS = ("id", "source_id", "order", "generate", "speaker", "text", "reading", "style_caption", "adopted_take_id",
              "adopted_take_no", "duration", "takes", "unrated", "best_rating", "stale", "generating", "failed")


class Tools:
    def __init__(self, client: Client) -> None:
        self.client = client
        self.specs: list[dict[str, Any]] = []
        self.handlers: dict[str, Callable[[dict[str, Any]], Any]] = {}
        self._add("list_projects", "プロジェクトの一覧（id・名前・元の台本の種類）を返します。", _schema(), self.list_projects)
        self._add("list_lines", "プロジェクトのセリフの一覧を返します。filter：all（既定）、unadopted（採用していない）、"
                  "stale（作り直しの印がある）、ungenerated（テイクがない）。",
                  _schema({"project_id": _STR, "filter": {"type": "string", "enum": ["all", "unadopted", "stale", "ungenerated"]}},
                          ["project_id"]), self.list_lines)
        self._add("list_takes", "セリフのテイクの一覧（番号・評価・長さ・採用）を返します。",
                  _schema({"line_id": _STR}, ["line_id"]), self.list_takes)
        self._add("preview_update_from_source", "元の台本から更新する前の、変わる所の一覧（確かめ用）を作ります。まだ何も変えません。"
                  "結果を人に見せてから apply_update_from_source を呼んでください。",
                  _schema({"project_id": _STR}, ["project_id"]), self.preview_update)
        self._add("apply_update_from_source", "preview_update_from_source で人が了承した内容で、元の台本から更新します。"
                  "choices は衝突したセルごとに source（元の台本の値）か app（このアプリの値）。",
                  _schema({"project_id": _STR, "preview_id": _STR,
                           "choices": {"type": "object", "additionalProperties": {"type": "string", "enum": ["source", "app"]}}},
                          ["project_id", "preview_id"]), self.apply_update)
        self._add("generate", "セリフのテイクを作る仕事を頼みます（生成する場所は設定のとおり）。仕事の番号が返ります。"
                  "終わったかは generation_status で確かめます。count は1セリフあたりの本数（1〜20）。",
                  _schema({"project_id": _STR, "line_ids": _IDS, "count": {"type": "integer", "minimum": 1, "maximum": 20}},
                          ["project_id", "line_ids", "count"]), self.generate)
        self._add("generation_status", "生成の仕事の状態（待っている・作っている・終わった・失敗）を返します。", _schema(),
                  self.generation_status)
        self._add("rate_take", "テイクに評価（1〜5 の星。null で外す）を付けます。",
                  _schema({"take_id": _STR, "rating": {"type": ["integer", "null"], "minimum": 1, "maximum": 5}},
                          ["take_id", "rating"]), self.rate_take)
        self._add("adopt_take", "セリフで使うテイクを採用します（take_id が null なら採用を外す）。",
                  _schema({"line_id": _STR, "take_id": {"type": ["string", "null"]}}, ["line_id", "take_id"]), self.adopt_take)
        self._add("preview_export_audio", "採用した音声の書き出しの見込み（件数・警告・ファイル名の例・書き出す場所）を返します。"
                  "省いた項目は、そのプロジェクトで前回選んだ値を使います。",
                  _schema({"project_id": _STR, **_EXPORT_OPTIONS}, ["project_id"]), self.preview_export)
        self._add("export_audio", "採用した音声を書き出します（manifest・字幕・通しの音声つき）。毎回新しいフォルダを作り、上書きしません。"
                  "省いた項目は、そのプロジェクトで前回選んだ値を使います。",
                  _schema({"project_id": _STR, **_EXPORT_OPTIONS}, ["project_id"]), self.export)

    def _add(self, name: str, description: str, schema: dict[str, Any], handler: Callable[[dict[str, Any]], Any]) -> None:
        self.specs.append({"name": name, "description": description, "inputSchema": schema})
        self.handlers[name] = handler

    # --- tools ---

    def list_projects(self, _: dict[str, Any]) -> Any:
        return [{"id": p["id"], "name": p["name"], "source_kind": p.get("source_kind")} for p in self.client.call("GET", "/projects")]

    def list_lines(self, args: dict[str, Any]) -> Any:
        lines = self.client.call("GET", f"/projects/{_id(args['project_id'])}/lines")["lines"]
        keep = {
            "unadopted": lambda line: line["generate"] and not line["adopted_take_id"],
            "stale": lambda line: bool(line["stale"]),
            "ungenerated": lambda line: line["generate"] and not line["takes"],
        }.get(args.get("filter") or "all", lambda _line: True)
        return [{key: line.get(key) for key in _LINE_KEYS} for line in lines if keep(line)]

    def list_takes(self, args: dict[str, Any]) -> Any:
        takes = self.client.call("GET", f"/lines/{_id(args['line_id'])}/takes")
        keys = ("id", "take_no", "rating", "rejected", "duration", "adopted", "created_at", "location", "path")
        items = takes.get("takes", takes) if isinstance(takes, dict) else takes
        return [{key: take.get(key) for key in keys if key in take} for take in items]

    def preview_update(self, args: dict[str, Any]) -> Any:
        return self.client.call("POST", f"/projects/{_id(args['project_id'])}/import/preview")

    def apply_update(self, args: dict[str, Any]) -> Any:
        body = {"preview_id": args["preview_id"], "choices": args.get("choices") or {}}
        return self.client.call("POST", f"/projects/{_id(args['project_id'])}/import/apply", body)

    def generate(self, args: dict[str, Any]) -> Any:
        body = {"project_id": args["project_id"], "line_ids": args["line_ids"], "count": int(args["count"])}
        return self.client.call("POST", "/generation/jobs", body)

    def generation_status(self, _: dict[str, Any]) -> Any:
        return self.client.call("GET", "/generation/status")

    def rate_take(self, args: dict[str, Any]) -> Any:
        return self.client.call("PATCH", f"/takes/{_id(args['take_id'])}", {"rating": args["rating"]})

    def adopt_take(self, args: dict[str, Any]) -> Any:
        return self.client.call("POST", f"/lines/{_id(args['line_id'])}/adopt", {"take_id": args["take_id"]})

    def _export_body(self, args: dict[str, Any]) -> dict[str, Any]:
        project = next((p for p in self.client.call("GET", "/projects") if p["id"] == args["project_id"]), None)
        if project is None:
            raise ToolError({"error": "project not found"})
        remembered = json.loads(project.get("export_prefs_json") or "{}")
        body = {key: remembered[key] for key in ("folder", *_EXPORT_OPTIONS) if key in remembered}
        body.update({key: args[key] for key in _EXPORT_OPTIONS if key in args})
        return body

    def preview_export(self, args: dict[str, Any]) -> Any:
        return self.client.call("POST", f"/projects/{_id(args['project_id'])}/exports/audio/preview", self._export_body(args))

    def export(self, args: dict[str, Any]) -> Any:
        return self.client.call("POST", f"/projects/{_id(args['project_id'])}/exports/audio", self._export_body(args))


def _id(value: Any) -> str:
    text = str(value)
    if not text or any(ch in text for ch in "/\\?#%") or text in (".", ".."):
        raise ToolError({"error": "invalid id"})
    return text


class Server:
    def __init__(self, tools: Tools) -> None:
        self.tools = tools

    def handle(self, message: dict[str, Any]) -> dict[str, Any] | None:
        method, msg_id = message.get("method"), message.get("id")
        if msg_id is None:  # a notification (initialized, cancelled, ...): nothing to answer
            return None
        try:
            if method == "initialize":
                asked = (message.get("params") or {}).get("protocolVersion")
                result: Any = {
                    "protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "gochamazevox", "version": __version__},
                    "instructions": INSTRUCTIONS,
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": self.tools.specs}
            elif method == "tools/call":
                result = self._call(message.get("params") or {})
            else:
                return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}
        except Exception as error:  # noqa: BLE001 - every failure becomes a JSON-RPC error, never a crash
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32603, "message": str(error)}}
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    def _call(self, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        handler = self.tools.handlers.get(name)
        if handler is None:
            return _text({"error": f"unknown tool: {name}"}, error=True)
        try:
            return _text(handler(params.get("arguments") or {}))
        except ToolError as error:
            return _text(error.payload, error=True)
        except AppUnavailable as error:
            return _text({"error": "GochamazeVox が起動していないか、つながりません。アプリを起動してから、もう一度試してください。",
                          "detail": str(error)}, error=True)
        except (KeyError, TypeError, ValueError) as error:
            return _text({"error": f"invalid arguments: {error}"}, error=True)


def _text(value: Any, *, error: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False, indent=1)}], "isError": error}


def serve(stdin: Any = None, stdout: Any = None, base_url: str | None = None) -> None:
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for stream in (stdin, stdout):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", newline="\n")
    server = Server(Tools(Client(base_url or os.environ.get(URL_ENV) or DEFAULT_URL)))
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
