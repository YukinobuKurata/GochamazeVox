"""Production-only schemas and complete, bounded confirmation text."""

from app.local_client import ToolError
from app.operations import _NON_EMPTY_STR as TEXT


def obj(fields, required=()):
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": fields,
        "required": list(required),
    }


def array(item, limit):
    return {"type": "array", "items": item, "minItems": 1, "maxItems": limit}


READINESS = obj(
    {
        "filename": TEXT,
        "project_id": TEXT,
        "line_ids": array(TEXT, 100),
        "speakers": array(TEXT, 100),
        "setup_request_id": TEXT,
        "import_request_id": TEXT,
    }
)
GROUP = obj({"name": TEXT, "assets": array(TEXT, 20)}, ["name", "assets"])
SPEAKER = obj(
    {
        "display_name": TEXT,
        "voice_mode": {"type": "string", "enum": ["reference", "voice_caption"]},
        "voice_caption": TEXT,
        "default_ref_set": TEXT,
        "ref_sets": array(GROUP, 20),
    },
    ["display_name", "voice_mode"],
)
FIELDS = {
    "setup_request_id": TEXT,
    "speakers": array(SPEAKER, 10),
    "engine": obj(
        {
            "candidate_id": {"type": "string", "enum": ["normal-local"]},
            "policy": {"type": "string", "enum": ["fill_missing"]},
        },
        ["candidate_id", "policy"],
    ),
    "existing": {"type": "string", "enum": ["reuse_exact_or_stop"]},
}


def confirmation(port, args, delta, details):
    lines = [
        f"GochamazeVox 制作準備 / 127.0.0.1:{port} / {args['setup_request_id']}",
        f"保存先 {details['data']}",
        "既存作品の変更なし・音声生成0本",
    ]
    if args.get("engine"):
        lines.append("通常版・ローカル / 補完 " + ("、".join(delta["engine_fields"]) or "なし"))
        for field, label in (
            ("itts_v5_dir", "Irodori-TTS"),
            ("itts_v5_python", "Python"),
            ("model_normal_path", "モデル"),
        ):
            lines.append(
                f"{label} {details['engine'][field]} {details['hashes'].get(field, '')[:12]}"
            )
        lines.append(f"トークナイザー {details['tokenizer']}")
    for row, want in zip(delta["speakers"], args.get("speakers", []), strict=True):
        if row["name"] != want["display_name"].strip() or row["mode"] != want["voice_mode"]:
            raise ToolError({"error": "preview_changed"})
        label = "新規登録" if row["action"] == "new" else "再利用"
        lines.append(f"{label} {row['name']}（関連{row['affected']['projects']}作品）")
        if row["mode"] == "voice_caption":
            lines.append("声質の説明 " + want["voice_caption"])
        for group in row["groups"]:
            lines.append(("既定 " if group["default"] else "グループ ") + group["name"])
            for clip in group["clips"]:
                lines.append(
                    f"{details['sources'][clip['asset']]} / {clip['seconds']:.3f}秒 / {clip['sha256'][:12]}"
                )
    lines.extend(
        "別グループ等と音声が一致 " + warning.split(":", 1)[1] for warning in delta["warnings"]
    )
    lines.append("以上の準備のみ。明細が最後まで見えない場合は取り消してください。")
    message = "\n".join(lines)
    if len(message) > 6000:
        raise ToolError({"error": "split_setup_review"})
    return message
