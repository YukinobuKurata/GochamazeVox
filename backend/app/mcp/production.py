"""A production connection can apply only one of its own reviewed previews."""
from __future__ import annotations

import json
import re
import secrets
import time
import unicodedata
from typing import Any

from app.local_client import ToolError
from app.mcp import setup
from app.operations import _IDS, _NON_EMPTY_STR, Tools

_LINE_IDS = {**_IDS, "items": _NON_EMPTY_STR}

_VARIANT = {
    "type": "object", "additionalProperties": False,
    "required": ["variant_id", "speed", "style_caption", "count"],
    "properties": {
        "variant_id": {"type": "string", "pattern": "^[a-zA-Z0-9_-]{1,40}$"},
        "speed": {"type": "number", "minimum": 0.25, "maximum": 4},
        "style_caption": _NON_EMPTY_STR,
        "count": {"type": "integer", "minimum": 1, "maximum": 20},
        "base_seed": {"type": "integer", "minimum": 0, "exclusiveMaximum": 2**62},
        "resume_job_id": _NON_EMPTY_STR,
    },
}
_VARIANT_LINES = {"type": "array", "minItems": 1, "maxItems": 20, "items": {
    "type": "object", "additionalProperties": False, "required": ["line_id", "variants"],
    "properties": {"line_id": _NON_EMPTY_STR,
                   "variants": {"type": "array", "minItems": 1, "maxItems": 20, "items": _VARIANT}},
}}

ACTIONS = {
    "production_setup": ("許可済み通常版の未設定項目と新規話者・参照WAVを一括準備。assetsは専用置き場のファイル名か許可IDのみ。", setup.FIELDS, ["setup_request_id"]),
    "variants": ("条件別に追加（最大20案、合計50本）。不足分は元の案と同条件でresume_job_idを指定", {
        "project_id": _NON_EMPTY_STR, "request_id": _NON_EMPTY_STR, "lines": _VARIANT_LINES,
        "model_kind": {"type": "string", "enum": ["normal", "pdd4"]}},
        ["project_id", "request_id", "model_kind", "lines"]),
    "csv": ("CSVを新規プロジェクトに取り込む", {"name": _NON_EMPTY_STR, "filename": _NON_EMPTY_STR, "import_request_id": _NON_EMPTY_STR},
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
        if quote.get("stale_count"):
            head.append(f"作り直しの印があるセリフ {quote['stale_count']}件。採用した音声を確認してください。")
        for row in rows[:8]:
            line = _display_text(row["id"], 36) or f"内部ID {row['line_id']}"
            head.append(f"台本ID {line}／テイク {row['take']}")
    if len(rows) > 8:
        head.append(f"ほか {len(rows) - 8}セリフ。全明細はこの依頼の見積もりをご確認ください。")
    return "\n".join(head)


_VOICE_LABELS = {"reference": "参照音声", "voice_caption": "声質の説明",
                 "speaker_inversion": "Speaker Inversion", "none": "指定なし"}
_WARNING_LABELS = {"voice_varies_per_line": "セリフごとに声が変わることがあります",
                   "voice_caption_column_ignored": "声質の欄は使用しません",
                   "ref_set_ignored": "参照音声グループは使用しません",
                   "no_voice": "声の指定がありません"}


def _variant_confirmation(args: dict, quote: dict, port: int) -> str:
    """The client must be able to show every approved variant, including the last."""
    def label(value):
        return _display_text(value, len(value or "") + 1)

    if (quote["project_id"] != args["project_id"] or quote["request_id"] != args["request_id"]
            or quote["model_kind"] != args["model_kind"] or quote["location"] != "local"
            or len(quote["lines"]) != len(args["lines"])):
        raise ToolError({"error": "preview_changed"})
    model = "PDD 4ステップ" if quote["model_kind"] == "pdd4" else "通常版"
    lines = [
        f"GochamazeVox 条件別生成 / 127.0.0.1:{port}",
        f"{label(quote['project'])}（{quote['project_id']}）／依頼 {quote['request_id']}",
        f"{len(quote['lines'])}セリフ・{quote['variant_count']}案・追加{quote['total']}本",
        f"{model}／ローカル／LoRAなし／{quote['audio_format'].upper()}",
        "セリフの設定・採用・評価は変更しません。",
    ]
    requested = {row["line_id"]: row["variants"] for row in args["lines"]}
    total = 0
    for row in quote["lines"]:
        lid = row["line_id"]
        if len(requested[lid]) != len(row["variants"]):
            raise ToolError({"error": "preview_changed"})
        lines.extend(["", f"台本ID {label(row['source_id'])}　{label(row['speaker'])}（{lid}）",
                      f"原文　{label(row['text'])}", f"読み　{label(row['reading']) or '（指定なし）'}",
                      f"読み上げ　{label(row['spoken'])}",
                      f"配役　{label(row['ref_set']) or _VOICE_LABELS.get(row['voice_mode'], row['voice_mode'])} ／ 既存{row['existing']}・待機等{row['pending']}本"])
        if row["warnings"]:
            lines.append("警告　" + "、".join(_WARNING_LABELS.get(w, w) for w in row["warnings"]))
        for item, expected in zip(row["variants"], requested[lid], strict=True):
            if any(item.get(k) != (v.strip() if k == "style_caption" else v) for k, v in expected.items()):
                raise ToolError({"error": "preview_changed"})
            resume = item.get("resume")
            seed = item.get("base_seed", "自動")
            if resume:
                seed = f"{resume['base_seed']}（不足分・元ジョブ {resume['job_id']}）"
            lines.append(f"案 {item['variant_id']}　{item['speed']}倍 × {item['count']}本　"
                         f"シード {seed} ／ {label(item['style_caption'])}")
            total += item["count"]
    message = "\n".join(lines)
    if total != quote["total"] or len(message) > 6000:
        raise ToolError({"error": "preview_changed" if total != quote["total"] else "split_variant_review"})
    return message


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
        tools._add("check_production_readiness", "静的診断。補助モデルのキャッシュは未確認。設定の「GPU・ワーカーも含めて確かめる」で確認。CSVファイル名または作品IDとセリフID、必須話者名、準備・取り込み依頼IDで照合。", setup.READINESS, self.readiness)
        self.specs.append(tools.specs[-1])
        self.handlers["check_production_readiness"] = tools.handlers["check_production_readiness"]
        tools._add("get_request_summary", "条件別生成の進捗、またはこの依頼で保存した音声だけを照会。take_idsはtakesのみ。",
                   setup.obj({
                       "project_id": _NON_EMPTY_STR, "request_id": _NON_EMPTY_STR,
                       "view": {"type": "string", "enum": ["progress", "takes"]},
                       "take_ids": {**setup.array(_NON_EMPTY_STR, 50), "uniqueItems": True},
                   }, ["project_id", "request_id", "view"]), self.summary)
        self.specs.append(tools.specs[-1])
        self.handlers["get_request_summary"] = tools.handlers["get_request_summary"]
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

    def summary(self, args):
        self.check()
        if "production_request_summary_v1" not in self.automation:
            raise ToolError({"error": "unsupported_automation"})
        return self.client.call("POST", f"/production/{self.instance}/request-summary", args)

    def readiness(self, args):
        self.check()
        if "production_readiness_v1" not in self.automation:
            raise ToolError({"error": "unsupported_automation"})
        data = self.client.call("POST", f"/production/{self.instance}/readiness", args)
        return {**data, "port": self.client.port, "data_dir_verified": True,
                "client_confirmation": self.enabled, "setup_enabled": "production_setup_v1" in self.automation}

    def prepare(self, operation, args):
        self.check()
        # prepare_* must never accept an application-level apply token.
        if not isinstance(args, dict) or not args.keys() <= ACTIONS[operation][1].keys():
            raise ToolError({"error": "invalid_arguments"})
        if operation == "variants" and not isinstance(args.get("lines"), list):
            raise ToolError({"error": "invalid_arguments"})
        if operation == "variants" and ("production_variants_v1" not in self.automation or (
                len(args["lines"]) > 1 and "production_variants_multi" not in self.automation)):
            raise ToolError({"error": "unsupported_automation"})
        if operation == "export" and "line_ids" in args and "production_export_selected" not in self.automation:
            raise ToolError({"status": 409, "error": "unsupported_automation"})
        pdd = operation in ("generation", "variants") and args.get("model_kind") == "pdd4"
        if pdd and "production_pdd4" not in self.automation:
            raise ToolError({"status": 409, "error": "unsupported_automation"})
        if operation == "production_setup" and (not self.enabled or "production_setup_v1" not in self.automation):
            raise ToolError({"error": "unsupported_automation"})
        if operation == "csv" and "import_request_id" in args and "production_readiness_v1" not in self.automation:
            raise ToolError({"error": "unsupported_automation"})
        path = f"/production/{self.instance}/{operation}"
        response = self.client.call("POST", path, args)
        if pdd and (response.get("model_kind") != "pdd4" or not response.get("project")
                    or response.get("location") != "local"):
            raise ToolError({"status": 409, "error": "unsupported_automation"})
        field = "preview_id" if operation == "csv" else "preview_token"
        if (operation == "production_setup" and field not in response) or (operation == "csv" and "completed" in response):
            return response
        token = response.pop(field)
        review_id = secrets.token_hex(16)
        if len(self.pending) >= 16:
            del self.pending[next(iter(self.pending))]
        display = response.get("changes", response)
        if operation == "csv":
            display = {"new": len(response["new"]), "excluded": [row["id"] for row in response["new"]
                                                                 if not row["generate"]], "issues": response["issues"]}
        if operation == "production_setup":
            msg = setup.confirmation(self.client.port, args, display, response.pop("confirmation"))
        elif operation == "variants":
            msg = _variant_confirmation(args, response, self.client.port)
        elif operation == "generation" and "project" not in response:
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
