"""CSV export and template generation for project scripts (Wide and Long formats)."""
from __future__ import annotations

from typing import Any

from app.services.repository import StudioRepository
from app.services.tabular.catalog import WIDE_A_TO_P_HEADERS
from app.services.tabular.codec import write_csv_rows


def export_project_to_csv(
    repo: StudioRepository,
    project_id: str,
    *,
    format_type: str = "wide",
    escape_csv_formulas: bool = False,
) -> tuple[str, dict[str, Any]]:
    """Export project dialogues to UTF-8 BOM CSV (Wide or Long), preserving extra_metadata columns."""
    project = repo.get_project(project_id)
    if not project:
        raise KeyError("プロジェクトが見つかりません。")

    dialogues = repo.list_project_dialogues(project_id)

    extra_keys: list[str] = []
    seen_extra: set[str] = set()
    for d in dialogues:
        for k in (d.get("extra_metadata") or {}).keys():
            if k not in seen_extra:
                seen_extra.add(k)
                extra_keys.append(k)

    if format_type == "long":
        headers = [
            "id",
            "character_id",
            "category",
            "original_text",
            "text",
            "tts_text",
            "original_speaker",
            "scene_id",
            "cut_id",
            "caption",
            "speed",
            "post_speed",
            "target_seconds",
            "seed",
            "enabled",
            "emotion",
            "acting_instruction",
            "output_filename",
            "notes",
            "tags",
            WIDE_A_TO_P_HEADERS["motion_prompt"],
            WIDE_A_TO_P_HEADERS["motion_prompt_ja"],
            WIDE_A_TO_P_HEADERS["extended_motion_prompt"],
            WIDE_A_TO_P_HEADERS["extended_motion_prompt_ja"],
            WIDE_A_TO_P_HEADERS["citation_display_required"],
            WIDE_A_TO_P_HEADERS["source"],
            WIDE_A_TO_P_HEADERS["reference_notes"],
            WIDE_A_TO_P_HEADERS["source_url"],
            *extra_keys,
        ]
        out_rows: list[list[Any]] = []
        for d in dialogues:
            extra = d.get("extra_metadata") or {}
            assignments = d.get("assignments") or [{}]
            for a in assignments:
                out_rows.append(
                    [
                        d.get("external_id", ""),
                        a.get("character_slug", ""),
                        d.get("category", ""),
                        d.get("original_text", ""),
                        d.get("text", ""),
                        a.get("tts_text") if a.get("tts_text") is not None else (d.get("tts_text") or ""),
                        d.get("original_speaker", ""),
                        d.get("scene_id", ""),
                        d.get("cut_id", ""),
                        a.get("caption") or "",
                        "" if a.get("speed") is None else a["speed"],
                        "" if a.get("post_speed") is None else a["post_speed"],
                        "" if a.get("target_seconds") is None else a["target_seconds"],
                        "" if a.get("seed") is None else a["seed"],
                        "" if not a else ("true" if a.get("enabled", True) else "false"),
                        a.get("emotion", ""),
                        a.get("acting_instruction", ""),
                        a.get("output_filename") or "",
                        d.get("notes", ""),
                        ",".join(d.get("tags") or []),
                        d.get("motion_prompt", ""),
                        d.get("motion_prompt_ja", ""),
                        d.get("extended_motion_prompt", ""),
                        d.get("extended_motion_prompt_ja", ""),
                        d.get("citation_display_required", ""),
                        d.get("source", ""),
                        d.get("reference_notes", ""),
                        d.get("source_url", ""),
                        *[extra.get(k, "") for k in extra_keys],
                    ]
                )
        csv_text = write_csv_rows(headers, out_rows, escape_csv_formulas=escape_csv_formulas)
        return csv_text, {
            "format_type": "long",
            "row_count": len(out_rows),
            "column_count": len(headers),
            "extra_columns": extra_keys,
        }

    chars = repo.list_characters(include_archived=False)
    preferred_slug_order = [c["slug"] for c in chars]
    found_slugs: list[str] = []
    seen_slugs: set[str] = set()
    used_char_extra_fields: dict[str, list[str]] = {}

    for d in dialogues:
        for a in d.get("assignments") or []:
            slug = str(a.get("character_slug") or "").strip()
            if not slug:
                continue
            if slug not in seen_slugs:
                seen_slugs.add(slug)
                found_slugs.append(slug)
            ef = used_char_extra_fields.setdefault(slug, [])
            for fname in ("tts_text", "speed", "post_speed", "target_seconds", "seed"):
                if a.get(fname) is not None and str(a.get(fname)).strip() != "" and fname not in ef:
                    ef.append(fname)

    if not found_slugs:
        found_slugs = list(preferred_slug_order)

    ordered_slugs = [s for s in preferred_slug_order if s in found_slugs] + [
        s for s in found_slugs if s not in preferred_slug_order
    ]

    char_col_specs: list[tuple[str, str, str]] = []
    for slug in ordered_slugs:
        char_col_specs.append((slug, "caption", f"{slug}_caption（声の生成用のプロンプト）"))
        for fname in used_char_extra_fields.get(slug, []):
            char_col_specs.append((slug, fname, f"{slug}_{fname}"))

    optional_std_fields: list[tuple[str, str]] = []
    for key, label in (
        ("tts_text", "tts_text"),
        ("scene_id", "scene_id"),
        ("cut_id", "cut_id"),
        ("common_caption", "common_caption"),
        ("common_speed", "common_speed"),
        ("notes", "notes"),
        ("tags", "tags"),
    ):
        if any(
            (bool(d.get(key)) if key != "common_speed" else d.get(key) is not None)
            for d in dialogues
        ):
            optional_std_fields.append((key, label))

    headers = [
        WIDE_A_TO_P_HEADERS["external_id"],
        WIDE_A_TO_P_HEADERS["category"],
        WIDE_A_TO_P_HEADERS["original_text"],
        WIDE_A_TO_P_HEADERS["text"],
        WIDE_A_TO_P_HEADERS["original_speaker"],
        *[hdr for _, _, hdr in char_col_specs],
        WIDE_A_TO_P_HEADERS["motion_prompt"],
        WIDE_A_TO_P_HEADERS["motion_prompt_ja"],
        WIDE_A_TO_P_HEADERS["extended_motion_prompt"],
        WIDE_A_TO_P_HEADERS["extended_motion_prompt_ja"],
        WIDE_A_TO_P_HEADERS["citation_display_required"],
        WIDE_A_TO_P_HEADERS["source"],
        WIDE_A_TO_P_HEADERS["reference_notes"],
        WIDE_A_TO_P_HEADERS["source_url"],
        *[label for _, label in optional_std_fields],
        *extra_keys,
    ]

    wide_rows: list[list[Any]] = []
    for d in dialogues:
        extra = d.get("extra_metadata") or {}
        assign_by_slug = {
            a["character_slug"]: a for a in (d.get("assignments") or []) if a.get("character_slug")
        }
        char_vals: list[Any] = []
        for slug, fname, _ in char_col_specs:
            a = assign_by_slug.get(slug)
            if not a:
                char_vals.append("")
            else:
                val = a.get(fname)
                char_vals.append("" if val is None else val)

        opt_vals: list[Any] = []
        for key, _ in optional_std_fields:
            if key == "tags":
                opt_vals.append(",".join(d.get("tags") or []))
            else:
                val = d.get(key)
                opt_vals.append("" if val is None else val)

        wide_rows.append(
            [
                d.get("external_id", ""),
                d.get("category", ""),
                d.get("original_text", ""),
                d.get("text", ""),
                d.get("original_speaker", ""),
                *char_vals,
                d.get("motion_prompt", ""),
                d.get("motion_prompt_ja", ""),
                d.get("extended_motion_prompt", ""),
                d.get("extended_motion_prompt_ja", ""),
                d.get("citation_display_required", ""),
                d.get("source", ""),
                d.get("reference_notes", ""),
                d.get("source_url", ""),
                *opt_vals,
                *[extra.get(k, "") for k in extra_keys],
            ]
        )

    csv_text = write_csv_rows(headers, wide_rows, escape_csv_formulas=escape_csv_formulas)
    return csv_text, {
        "format_type": "wide",
        "row_count": len(dialogues),
        "column_count": len(headers),
        "extra_columns": extra_keys,
    }


def build_csv_template(
    characters: list[dict[str, Any]],
    *,
    format_type: str = "wide",
) -> str:
    """Build a UTF-8 BOM sample CSV template for Wide or Long format."""
    slugs = [c["slug"] for c in characters] or ["speaker_a", "speaker_b", "speaker_c"]

    if format_type == "long":
        headers = [
            "id",
            "character_id",
            "category",
            "text",
            "caption",
            "speed",
            "tts_text",
            "notes",
        ]
        rows = [
            [
                "0001",
                slugs[0],
                "導入",
                "こんにちは、今日は良い天気ですね。",
                "明るく元気な声で、楽しそうに",
                "1.0",
                "",
                "サンプル行1",
            ],
            [
                "0002",
                slugs[1] if len(slugs) > 1 else slugs[0],
                "解説",
                "ほんとだね！お散歩に行きたくなるね。",
                "落ち着いたトーンで、優しく微笑むように",
                "1.0",
                "",
                "サンプル行2",
            ],
        ]
        return write_csv_rows(headers, rows)

    char_headers = [f"{slug}_caption（声の生成用のプロンプト）" for slug in slugs]
    headers = [
        WIDE_A_TO_P_HEADERS["external_id"],
        WIDE_A_TO_P_HEADERS["category"],
        WIDE_A_TO_P_HEADERS["original_text"],
        WIDE_A_TO_P_HEADERS["text"],
        WIDE_A_TO_P_HEADERS["original_speaker"],
        *char_headers,
        WIDE_A_TO_P_HEADERS["motion_prompt"],
        WIDE_A_TO_P_HEADERS["motion_prompt_ja"],
        WIDE_A_TO_P_HEADERS["extended_motion_prompt"],
        WIDE_A_TO_P_HEADERS["extended_motion_prompt_ja"],
        WIDE_A_TO_P_HEADERS["citation_display_required"],
        WIDE_A_TO_P_HEADERS["source"],
        WIDE_A_TO_P_HEADERS["reference_notes"],
        WIDE_A_TO_P_HEADERS["source_url"],
    ]
    row1_chars = ["明るく元気な声で、楽しそうに"] + [""] * (len(slugs) - 1)
    row2_chars = ([""] + ["落ち着いた声で、優しく相槌を打つように"] + [""] * max(0, len(slugs) - 2))[: len(slugs)]
    rows = [
        [
            "0001",
            "導入",
            "こんにちは、今日は良い天気ですね。",
            "こんにちは、今日は良い天気ですね。",
            slugs[0],
            *row1_chars,
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
        ],
        [
            "0002",
            "解説",
            "ほんとだね！お散歩に行きたくなるね。",
            "ほんとだね！お散歩に行きたくなるね。",
            slugs[1] if len(slugs) > 1 else slugs[0],
            *row2_chars,
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
        ],
    ]
    return write_csv_rows(headers, rows)
