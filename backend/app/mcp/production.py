"""A production connection can apply only one of its own reviewed previews."""
from __future__ import annotations

import json
import re
import secrets
import time
import unicodedata
from typing import Any

from app.local_client import ToolError
from app.operations import _IDS, _NON_EMPTY_STR, Tools

_LINE_IDS = {**_IDS, "items": _NON_EMPTY_STR}

ACTIONS = {
    "csv": ("CSVを新規プロジェクトに取り込む", {"name": _NON_EMPTY_STR, "filename": _NON_EMPTY_STR},
            ["name", "filename"]),
    "reading": ("読みだけを1行変更する", {"project_id": _NON_EMPTY_STR, "line_id": _NON_EMPTY_STR,
                                 "reading": _NON_EMPTY_STR},
                ["project_id", "line_id", "reading"]),
    "generation": ("ローカル音声生成（LoRAなし）", {
        "project_id": _NON_EMPTY_STR, "line_ids": _IDS, "count": {"type": "integer", "minimum": 1, "maximum": 20},
        "model_kind": {"type": "string", "enum": ["pdd4"]},
        "mode": {"type": "string", "enum": ["total", "add"]}, "request_id": _NON_EMPTY_STR},
        ["project_id", "line_ids", "count", "mode", "request_id"]),
    "export": ("採用済みの行別WAVのみを既定の保存先へ出力（line_ids指定時は対象セリフのみ）",
               {"project_id": _NON_EMPTY_STR, "line_ids": _LINE_IDS},
               ["project_id"]),
}
INSTRUCTIONS = (
    "GochamazeVox 制作専用。最初に get_app_info で接続を確認。prepare_* は見積もり。"
    "差分を報告し、実行依頼がある時だけ apply_production へ確認番号を渡す。本人が確認画面で許可する。"
    "拒否・不明・失敗時は停止。自動再送や他の接続による代行は禁止。試聴・採用は本人がGUIで行う。"
)


def _display_text(value: str | None, limit: int) -> str:
    # Keep user data on one line, including Unicode line and direction controls.
    clean = "".join(" " if unicodedata.category(c)[0] in ("C", "Z") else c for c in (value or ""))
    clean = " ".join(clean.split())
    return clean if len(clean) <= limit else clean[:limit - 1] + "…"


def _project_confirmation(operation: str, args: dict, quote: dict, port: int) -> str:
    title = "音声を生成" if operation == "generation" else "採用済み音声を書き出し"
    project = _display_text(quote.get("project"), 100)
    if not project or quote.get("project_id") != args["project_id"]:
        raise ToolError({"error": "unsupported_automation"})
    head = [
        f"GochamazeVox 制作 / 127.0.0.1:{port}",
        title,
        f"プロジェクト　{project}（ID {args['project_id']}）",
    ]
    if operation == "generation":
        rows = quote["lines"]
        count, total = args["count"], quote["total"]
        goal = f"合計を各{count}本にそろえる" if args["mode"] == "total" else f"各{count}本を追加する"
        model = "Irodori-TTS v5-Small"
        if quote["model_kind"] == "pdd4":
            model += "（PDD 4ステップ）"
        elif quote["model_kind"] != "normal":
            model += f"（{_display_text(quote['model_kind'], 16)}）"
        head.extend([
            f"指定 {len(rows)}セリフ／今回追加 {total}本／{goal}",
            f"{model}／ローカル／LoRAなし",
        ])
        skipped = sum(bool(row["skip"]) for row in rows)
        warned = sum(bool(row["warnings"]) for row in rows)
        errors = sum(bool(row["error"]) for row in rows)
        if skipped or warned or errors:
            head.append(f"追加なし {skipped}セリフ／警告 {warned}セリフ／エラー {errors}セリフ")
        for row in rows[:8]:
            line = _display_text(row["source_id"], 36) or f"内部ID {row['line_id']}"
            speaker = _display_text(row["speaker"], 40) or "話者指定なし"
            head.append(f"台本ID {line}／{speaker}／追加 {row['add']}本")
    else:
        rows = quote["adopted"]
        if quote.get("scope") == "selected":
            requested = quote.get("requested_count", len(args.get("line_ids") or ()))
            skipped = quote.get("skipped_count", max(0, requested - quote["audio_count"]))
            summary = f"指定 {requested}セリフのうち採用済み音声 {quote['audio_count']}セリフ"
            if skipped:
                summary += f"（出力対象外 {skipped}セリフ）"
        else:
            summary = f"このプロジェクトの採用済み音声 {quote['audio_count']}セリフ"
        head.extend([
            summary,
            f"出力　行別WAV {quote['audio_count']}本、管理ファイル2件",
            "保存先　このアプリの既定の書き出しフォルダー",
        ])
        for row in rows[:8]:
            line = _display_text(row["id"], 36) or f"内部ID {row['line_id']}"
            head.append(f"台本ID {line}／テイク {row['take']}")
    if len(rows) > 8:
        head.append(f"ほか {len(rows) - 8}セリフ。全明細はこの依頼の見積もりをご確認ください。")
    return "\n".join(head)


def confirm(stdin, stdout, message: str) -> bool:
    """Only an affirmative client response to this challenge is consent."""
    key = secrets.token_hex(16)
    request = {"jsonrpc": "2.0", "id": key, "method": "elicitation/create", "params": {
        "message": message,
        "requestedSchema": {"type": "object", "properties": {
            "approve": {"type": "boolean", "title": "上記の1件を実行する"}
        }, "required": ["approve"]},
    }}
    stdout.write(json.dumps(request, ensure_ascii=False) + "\n")
    stdout.flush()
    while raw := stdin.readline():
        reply = json.loads(raw)
        if not isinstance(reply, dict) or reply.get("jsonrpc") != "2.0":
            return False
        if reply.get("method") == "ping":
            stdout.write(json.dumps({"jsonrpc": "2.0", "id": reply.get("id"), "result": {}}) + "\n")
            stdout.flush()
            continue
        if reply.get("id") != key or "error" in reply or "method" in reply:
            return False
        result = reply.get("result") or {}
        return result.get("action") == "accept" and (result.get("content") or {}).get("approve") is True
    return False


class Production:
    def __init__(self, tools: Tools, allowed: frozenset[str], ask):
        self.client = tools.client
        self.ask = ask
        self.instance = None
        self.automation: list[str] = []
        self.pending: dict[str, tuple] = {}
        self.enabled = False
        allowed = allowed | {"list_speakers", "get_speaker", "get_request"}
        self.specs = [spec for spec in tools.specs if spec["name"] in allowed]
        self.handlers = {name: self.guarded(handler) for name, handler in tools.handlers.items()
                         if name in allowed}
        self.handlers["get_app_info"] = self.info
        for operation, (label, fields, required) in ACTIONS.items():
            tools._add("prepare_" + operation, label + "見積もり。CSVはproduction-inbox内のファイル名のみ。"
                       "変更なし。確認番号は15分・1回限り。",
                       {"type": "object", "properties": fields, "required": required, "additionalProperties": False},
                       lambda args, op=operation: self.prepare(op, args))
            self.specs.append(tools.specs[-1])
            self.handlers["prepare_" + operation] = tools.handlers["prepare_" + operation]
        tools._add("apply_production", "指定の確認番号で本人の確認画面を開き、許可時だけ直前の条件で実行。",
                   {"type": "object", "properties": {"review_id": _NON_EMPTY_STR},
                    "required": ["review_id"], "additionalProperties": False}, self.apply)
        self.specs.append(tools.specs[-1])
        self.handlers["apply_production"] = tools.handlers["apply_production"]

    def guarded(self, handler):
        def call(args):
            self.check()
            return handler(args)
        return call

    def info(self, args):
        if args:
            raise ToolError({"error": "invalid_arguments"})
        info = self.client.call("GET", "/app/info")
        token = info.get("production_instance")
        if token != self.instance:
            self.pending.clear()
        self.instance = None
        self.automation = []
        if not info.get("data_dir_verified") or not isinstance(token, str) or not re.fullmatch("[0-9a-f]{32}", token):
            raise ToolError({"error": "unsupported_automation"})
        self.instance = token
        self.automation = list(info.get("automation") or [])
        return {key: info[key] for key in ("app_name", "version", "schema_version", "automation",
                                            "port", "data_dir_verified")} | {
            "read_only": False, "production": True, "client_confirmation": self.enabled,
        }

    def check(self):
        info = self.client.call("GET", "/app/info") if self.instance else None
        if not info or info.get("production_instance") != self.instance:
            self.pending.clear()
            self.instance = None
            self.automation = []
            raise ToolError({"error": "verify_connection"})
        self.automation = list(info.get("automation") or [])

    def prepare(self, operation, args):
        self.check()
        if operation == "export" and "line_ids" in args and "production_export_selected" not in self.automation:
            raise ToolError({"status": 409, "error": "unsupported_automation"})
        pdd = operation == "generation" and args.get("model_kind") == "pdd4"
        if pdd and "production_pdd4" not in self.automation:
            raise ToolError({"status": 409, "error": "unsupported_automation"})
        path = f"/production/{self.instance}/{operation}"
        response = self.client.call("POST", path, args)
        if pdd and (response.get("model_kind") != "pdd4" or not response.get("project")
                    or response.get("location") != "local"):
            raise ToolError({"status": 409, "error": "unsupported_automation"})
        field = "preview_id" if operation == "csv" else "preview_token"
        token = response.pop(field)
        review_id = secrets.token_hex(16)
        if len(self.pending) >= 16:
            del self.pending[next(iter(self.pending))]
        display = response.get("changes", response)
        if operation == "csv":
            display = {"new": len(response["new"]), "excluded": [row["id"] for row in response["new"]
                                                                 if not row["generate"]], "issues": response["issues"]}
        if operation == "generation" and "project" not in response:
            # The adapter can be updated while the old application process is still running.
            display = {k: response[k] for k in ("total", "model_kind", "location")}
            msg = (f"GochamazeVox 制作 / 127.0.0.1:{self.client.port}\n{ACTIONS[operation][0]}\n"
                   "このサーバーの見積もりではプロジェクト名と台本IDを表示できません。\n"
                   + json.dumps([args, display], ensure_ascii=False, separators=(",", ":")))
        elif operation in ("generation", "export"):
            quote = response if operation == "generation" else response["changes"]
            if operation == "export" and "line_ids" in args:
                if quote.get("scope") != "selected" or quote.get("requested_count") != len(args["line_ids"]):
                    raise ToolError({"status": 409, "error": "unsupported_automation"})
            msg = _project_confirmation(operation, args, quote, self.client.port)
        else:
            msg = (f"GochamazeVox 制作 / 127.0.0.1:{self.client.port}\n{ACTIONS[operation][0]}\n"
                   + json.dumps([args, display], ensure_ascii=False, separators=(",", ":")))
        self.pending[review_id] = (time.monotonic(), path, {**args, field: token}, msg)
        return {"review_id": review_id, **response}

    def apply(self, args: dict[str, Any]):
        entry = self.pending.pop(args["review_id"], None)
        if entry is None:
            raise ToolError({"error": "preview_changed"})
        start, path, body, msg = entry
        self.check()
        if time.monotonic() - start > 900:
            raise ToolError({"error": "preview_changed"})
        if not self.enabled or not self.ask(msg):
            raise ToolError({"error": "approval_declined"})
        self.check()
        if time.monotonic() - start > 900:
            raise ToolError({"error": "preview_changed"})
        return self.client.call("POST", path, body)
