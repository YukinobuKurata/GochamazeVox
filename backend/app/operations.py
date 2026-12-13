"""Agent operations shared by the MCP and command-line adapters."""
from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from app.domain.retry import can_retry_job
from app.local_client import Client, ToolError


def _schema(properties: dict[str, Any] | None = None, required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": properties or {}, "required": required or [], "additionalProperties": False}


_STR = {"type": "string"}
_NON_EMPTY_STR = {"type": "string", "minLength": 1}
_IDS = {"type": "array", "maxItems": 5000, "items": _STR, "minItems": 1, "uniqueItems": True}
_EXPORT_OPTIONS = {
    "scope": {"type": "string", "enum": ["all", "selected"], "description": "all＝採用済みのすべて、selected＝line_ids のセリフだけ"},
    "line_ids": {"type": "array", "items": {"type": "string"}, "description": "scope が selected の時のセリフの id"},
    "combined_srt": {"type": "boolean", "description": "通しの字幕（SRT）も書き出す"},
    "combined_wav": {"type": "boolean", "description": "通しの音声（WAV または MP3）も書き出す"},
    "audio_format": {"type": "string", "enum": ["wav", "mp3"], "description": "書き出す音声の形式（wav または mp3）"},
    "gap_sec": {"type": "number", "minimum": 0, "description": "セリフの間（秒）"},
    "speaker_names": {"type": "boolean", "description": "字幕に話者の名前を付ける"},
    "per_line_srt": {"type": "boolean", "description": "セリフごとの字幕（SRT）も書き出す"},
}
_LINE_KEYS = ("id", "source_id", "order", "generate", "speaker", "text", "reading", "style_caption", "adopted_take_id",
              "adopted_take_no", "duration", "takes", "unrated", "rejected", "best_rating", "stale", "generating", "failed")


def _page(items: list, args: dict) -> list:
    start = args.get("offset", 0)
    return items[start:start + args.get("limit", len(items))]


_PAGE = {"offset": {"type": "integer", "minimum": 0}, "limit": {"type": "integer", "minimum": 1, "maximum": 500}}


def _one(items: list, key: str) -> dict:
    for item in items:
        if item["id"] == key:
            return item
    raise ToolError({"status": 404, "error": "not_found"})


class Tools:
    def __init__(self, client: Client) -> None:
        self.client = client
        self.specs: list[dict[str, Any]] = []
        self.handlers: dict[str, Callable[[dict[str, Any]], Any]] = {}
        self._add("list_projects", "プロジェクトの一覧（id・名前・元の台本の種類）を返します。", _schema(), self.list_projects)
        self._add("list_lines", "プロジェクトのセリフの一覧を返します。filter：all（既定）、unadopted（採用していない）、"
                  "stale（作り直しの印がある）、ungenerated（生成対象で未削除テイクが0本。待機・生成中や削除済みボツのみも含み、未削除ボツがある行は除く）。",
                  _schema({**_PAGE, "project_id": _STR, "filter": {"type": "string", "enum": ["all", "unadopted", "stale", "ungenerated"]}},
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
        generation = {"project_id": _STR, "line_ids": _IDS,
                      "count": {"type": "integer", "minimum": 1, "maximum": 20},
                      "mode": {"type": "string", "enum": ["add", "total"]},
                      "base_seed": {"type": "integer", "minimum": 0, "maximum": 2**62}}
        required = ["project_id", "line_ids", "count"]
        self._add("preview_generation",
                  "このPCで追加する本数・除外・警告を確認（ジョブは作成しない）。total は既存（未削除ボツ含む）と待機・実行中の残りを引いた不足分、add は指定本数を追加。"
                  "未削除ボツは existing に含まれるが adoptable からは除かれる。",
                  _schema(generation, required),
                  lambda a: self.client.call("POST", "/generation/preview", {**a, "location": "local"}))
        self._add("get_request", "通信切断後に依頼IDから発行済みジョブを取得します。",
                  _schema({"request_id": _NON_EMPTY_STR}, ["request_id"]),
                  lambda a: self.client.call("GET", f"/generation/requests/{_id(a['request_id'])}"))
        for action, label in (
            ("retry", "一時障害で失敗した残りだけ再試行（preview_changed は再見積もりが必要）"),
            ("cancel", "指定した生成だけ停止"),
        ):
            self._add(action + "_job", "このPCのジョブを指定し、" + label + "します。",
                      _schema({"project_id": _STR, "job_id": _STR}, ["project_id", "job_id"]),
                      lambda a, op=action: self.client.call("POST", f"/projects/{_id(a['project_id'])}/jobs/{_id(a['job_id'])}/{op}"))
        self._add("generate", "依頼IDとpreview_token指定時はこのPCで生成。省略時は従来の設定を使用。仕事の番号が返ります。"
                  "終わったかは generation_status で確かめます。count は1セリフあたりの本数（1〜20）。",
                  _schema({**generation, "request_id": _NON_EMPTY_STR, "preview_token": _NON_EMPTY_STR}, required),
                  self.generate)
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

        self._add("get_app_info", "稼働中のアプリの版と利用可能な機能を調べます。", _schema(), self.app_info)
        self._add("get_project", "プロジェクトと生成・採用件数を調べます。",
                  _schema({"project_id": _STR}, ["project_id"]), self.project)
        self._add("list_speakers", "話者を一覧にします。", _schema(_PAGE), self.speakers)
        self._add("get_speaker", "話者と参照音声グループの設定を確認します。",
                  _schema({"speaker_id": _STR}, ["speaker_id"]), self.speaker)
        self._add("get_line", "セリフと生成条件を調べます。",
                  _schema({"project_id": _STR, "line_id": _STR}, ["project_id", "line_id"]), self.line)
        self._add("get_take", "指定したセリフのテイクのシードと生成条件を調べます。",
                  _schema({"line_id": _STR, "take_id": _STR}, ["line_id", "take_id"]), self.take)
        self._add("list_jobs", "完了分を含む生成ジョブを調べます。project_id と job_ids で限定できます。",
                  _schema({**_PAGE, "project_id": _STR, "job_ids": _IDS}), self.jobs)
        self._add("get_job", "生成ジョブの進捗、残り本数と失敗原因を確認します。",
                  _schema({"job_id": _STR}, ["job_id"]), lambda a: _one(self.jobs({"job_ids": [a["job_id"]]}), a["job_id"]))

        self._add("preview_reading", "辞書適用後の読み上げと生成設定を確認。",
                  _schema({"line_id": _STR}, ["line_id"]),
                  lambda a: self.client.call("GET", f"/lines/{_id(a['line_id'])}/send-preview"))
        self._add("list_dictionary_entries", "辞書IDを省くと辞書一覧、指定時はその単語一覧。",
                  _schema({"dictionary_id": _STR, **_PAGE}), self.entries)
        changes = _schema({
            **{field: _STR for field in ("text", "reading", "style_caption", "speaker", "ref_set_name")},
            "speed": {"type": ["number", "null"]}, "seed": {"type": ["integer", "null"]},
        })
        edits = {"type": "array", "minItems": 1, "maxItems": 500,
                 "items": _schema({"line_id": _STR, "changes": changes}, ["line_id", "changes"])}
        self._review("create_project", "空のプロジェクトを作成", "/projects", {"name": _STR}, ["name"])
        self._review("set_source", "元の台本を接続。取り込みは別操作", "/projects/{project_id}/source",
                     {"project_id": _STR, "kind": {"type": "string", "enum": ["csv", "ods", "xlsx", "google"]},
                      "locator": _STR, "tab_name": _STR, "id_prefix": _STR}, ["project_id", "kind", "locator"])
        self._review("update_lines", "セリフの指定項目だけ一括更新", "/projects/{project_id}/edit",
                     {"project_id": _STR, "edits": edits}, ["project_id", "edits"])
        self._review("add_lines", "改行区切りのセリフや表を追加", "/projects/{project_id}/add",
                     {"project_id": _STR, "text": _STR}, ["project_id", "text"])
        self._review("reject_take", "ボツ指定・解除。ボツにすると採用も外れる", "/takes/{take_id}/reject",
                     {"take_id": _STR, "rejected": {"type": "boolean"}}, ["take_id", "rejected"])
        self._review("add_dictionary_entry", "既存辞書に単語を登録", "/dictionaries/{dictionary_id}/entry",
                     {"dictionary_id": _STR, "surface": _STR, "reading": _STR}, ["dictionary_id", "surface", "reading"])

    def _review(self, name, label, route, properties, required):
        def handler(args):
            body = dict(args)
            ids = {k: _id(body.pop(k)) for k in required if "{" + k + "}" in route}
            return self.client.call("POST", "/automation" + route.format(**ids), body)
        self._add(name, label + "。まずpreview_tokenなしで差分を提示。人の了承後だけ同じ引数と返されたpreview_tokenで適用。",
                  _schema({**properties, "preview_token": _STR}, required), handler)

    def entries(self, args):
        if "dictionary_id" not in args:
            return _page(self.client.call("GET", "/dictionaries")["dictionaries"], args)
        return _page(self.client.call("GET", f"/dictionaries/{_id(args['dictionary_id'])}/entries"), args)

    def app_info(self, _: dict) -> dict:
        info = self.client.call("GET", "/app/info")
        result = {key: info[key] for key in ("app_name", "version", "schema_version", "automation") if key in info}
        if getattr(self.client, "expected", None) is not None:
            result.update(port=info["port"], data_dir_verified=info["data_dir_verified"])
        return result

    def project(self, args: dict) -> dict:
        project = _one(self.list_projects({}), args["project_id"])
        lines = self.list_lines(args)
        return {**project, "lines": len(lines), "enabled": sum(bool(l["generate"]) for l in lines),
                "adopted": sum(bool(l["adopted_take_id"]) for l in lines),
                "ungenerated": sum(bool(l["generate"] and not l["takes"]) for l in lines)}

    def speakers(self, args: dict) -> list:
        return _page([{k: v for k, v in row.items() if k in ("id", "display_name", "voice_mode", "slug")}
                      for row in self.client.call("GET", "/characters")], args)

    def speaker(self, args: dict) -> dict:
        row = self.client.call("GET", f"/characters/{_id(args['speaker_id'])}")
        info = {k: v for k, v in row.items() if k in ("id", "display_name", "voice_mode", "speed", "seed_mode", "cfg")}
        info["ref_sets"] = [{**{k: group[k] for k in ("id", "name", "is_default")}, "clips": len(group["clips"])}
                            for group in row["ref_sets"]]
        return info

    def line(self, args: dict) -> dict:
        rows = self.client.call("GET", f"/projects/{_id(args['project_id'])}/lines")["lines"]
        return {k: v for k, v in _one(rows, args["line_id"]).items() if k != "passthrough"}

    def take(self, args: dict) -> dict:
        rows = self.client.call("GET", f"/lines/{_id(args['line_id'])}/takes")
        return _one(rows, args["take_id"])

    def jobs(self, args: dict) -> list:
        if "job_query" in self.app_info({}).get("automation", []):
            return self.client.call("POST", "/generation/query", args)
        rows = self.client.call("GET", "/generation/jobs?active=false")
        wanted = set(args.get("job_ids", []))
        keys = ("id", "project_id", "line_id", "status", "requested_count", "done_count", "error_code", "created_at", "finished_at")
        result = []
        for job in rows:
            if wanted and job["id"] not in wanted or "project_id" in args and job["project_id"] != args["project_id"]:
                continue
            left = job["requested_count"] - job["done_count"]
            location = job["options"].get("location", "local")
            result.append({**{key: job[key] for key in keys}, "remaining": left,
                           "location": location,
                           "can_retry": can_retry_job(
                               status=job["status"], remaining=left, error_code=job["error_code"],
                               location=location, local_only=True,
                               conditions_valid=job.get("can_retry", True),
                           )})
        return _page(result, args)

    def _add(self, name: str, description: str, schema: dict[str, Any], handler: Callable[[dict[str, Any]], Any]) -> None:
        self.specs.append({"name": name, "description": description, "inputSchema": schema})
        def checked(args):
            _validate(schema, args)
            return handler(args)
        self.handlers[name] = checked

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
        return _page([{key: line.get(key) for key in _LINE_KEYS} for line in lines if keep(line)], args)

    def list_takes(self, args: dict[str, Any]) -> Any:
        takes = self.client.call("GET", f"/lines/{_id(args['line_id'])}/takes")
        keys = ("id", "take_no", "rating", "rejected", "file_deleted", "duration", "adopted", "created_at", "location", "path")
        items = takes.get("takes", takes) if isinstance(takes, dict) else takes
        return [{key: take.get(key) for key in keys if key in take} for take in items]

    def preview_update(self, args: dict[str, Any]) -> Any:
        return self.client.call("POST", f"/projects/{_id(args['project_id'])}/import/preview")

    def apply_update(self, args: dict[str, Any]) -> Any:
        body = {"preview_id": args["preview_id"], "choices": args.get("choices") or {}}
        if "reviewed_edits" in self.app_info({}).get("automation", []):
            body["verify_snapshot"] = True
        return self.client.call("POST", f"/projects/{_id(args['project_id'])}/import/apply", body)

    def generate(self, args: dict[str, Any], *, selector: str | None = None) -> Any:
        body = dict(args)
        if any(k in args for k in ("request_id", "preview_token", "mode", "base_seed")):
            if "request_id" not in self.app_info({}).get("automation", []):
                raise ToolError({"status": 409, "error": "unsupported_automation"})
            body["location"] = "local"
            if selector is not None:
                body["selector"] = selector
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
            raise ToolError({"status": 404, "error": "not_found"})
        remembered = json.loads(project.get("export_prefs_json") or "{}")
        body = {key: remembered[key] for key in ("folder", *_EXPORT_OPTIONS) if key in remembered}
        body.update({key: args[key] for key in _EXPORT_OPTIONS if key in args})
        ids = body.get("line_ids") or []
        if (body.get("scope") == "selected") != bool(ids) or len(set(ids)) != len(ids):
            raise ToolError({"status": 422, "error": "invalid_selection"})
        if ids and not set(ids) <= {row["id"] for row in self.list_lines({"project_id": args["project_id"]})}:
            raise ToolError({"status": 422, "error": "invalid_selection"})
        return body

    def preview_export(self, args: dict[str, Any]) -> Any:
        return self.client.call("POST", f"/projects/{_id(args['project_id'])}/exports/audio/preview", self._export_body(args))

    def export(self, args: dict[str, Any]) -> Any:
        body = self._export_body(args)
        if "export_receipt" in self.app_info({}).get("automation", []):
            body["include_verification"] = True
        return self.client.call("POST", f"/projects/{_id(args['project_id'])}/exports/audio", body)


def _validate(spec: dict, value: Any) -> None:
    # Validate the small JSON Schema subset used by these tools, including unknown fields.
    types = spec.get("type")
    types = types if isinstance(types, list) else [types]
    kind = {str: "string", int: "integer", float: "number", bool: "boolean", dict: "object",
            list: "array", type(None): "null"}.get(type(value))
    bad = ToolError({"status": 422, "error": "invalid_arguments"})
    if kind not in types and not (kind == "integer" and "number" in types):
        raise bad
    if "enum" in spec and value not in spec["enum"]:
        raise bad
    if kind == "string" and "minLength" in spec:
        if len(value.strip()) < spec["minLength"]:
            raise bad
    if kind in ("integer", "number"):
        if not spec.get("minimum", -1e100) <= value <= spec.get("maximum", 1e100):
            raise bad
    if kind == "array":
        if not spec.get("minItems", 0) <= len(value) <= spec.get("maxItems", 5000):
            raise bad
        for item in value:
            _validate(spec["items"], item)
        if spec.get("uniqueItems") and len(set(value)) != len(value):
            raise bad
    if kind == "object":
        if not set(spec.get("required", [])) <= value.keys():
            raise bad
        for key, item in value.items():
            child = spec.get("properties", {}).get(key, spec.get("additionalProperties"))
            if not child:
                raise bad
            _validate(child, item)


def _id(value: Any) -> str:
    text = str(value)
    if not text.isascii() or not text or any(not (ch.isalnum() or ch in "-_") for ch in text):
        raise ToolError({"error": "invalid id"})
    return text
