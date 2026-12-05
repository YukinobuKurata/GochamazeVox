"""Non-interactive UTF-8 JSON CLI for controlling GochamazeVox from AI agents and scripts."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from app.agent.client import (
    DEFAULT_BASE_URL,
    AgentApiError,
    GochamazeVoxClient,
    GochamazeVoxError,
    ServerNotRunningError,
)


def _split_csv_list(values: list[str] | None) -> list[str]:
    if not values:
        return []
    result: list[str] = []
    for raw in values:
        for part in raw.split(","):
            cleaned = part.strip()
            if cleaned:
                result.append(cleaned)
    return result


def _load_items_payload(items_json: str | None, items_file: str | None) -> list[dict[str, Any]]:
    if items_json and items_file:
        raise AgentApiError(
            "Specify only one of --items-json or --items-file.",
            code="INVALID_ARGUMENT",
        )
    if items_file:
        raw_text = (
            sys.stdin.read()
            if items_file == "-"
            else Path(items_file).read_text(encoding="utf-8")
        )
    elif items_json:
        raw_text = items_json
    else:
        raise AgentApiError(
            "Specify --items-json or --items-file (use '-' for stdin).",
            code="INVALID_ARGUMENT",
        )
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise AgentApiError(f"Invalid JSON for items: {exc}", code="INVALID_JSON") from exc
    if isinstance(parsed, dict) and isinstance(parsed.get("items"), list):
        parsed = parsed["items"]
    if not isinstance(parsed, list) or not all(isinstance(x, dict) for x in parsed):
        raise AgentApiError(
            "items JSON must be a list of objects (or an object with an 'items' list).",
            code="INVALID_JSON",
        )
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gochamazevox-cli",
        description="Non-interactive JSON CLI for GochamazeVox local REST API.",
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help=f"GochamazeVox server base URL (default: env GOCHAMAZEVOX_BASE_URL or {DEFAULT_BASE_URL})",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="Default HTTP timeout in seconds (default: 30.0)",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # 1. health
    sub.add_parser("health", help="Check server health and engine status")

    # 2. diagnostics
    p_diag = sub.add_parser("diagnostics", help="Fetch environment diagnostics, models, and style emojis")
    p_diag.add_argument("--probe-worker", action="store_true", help="Probe GPU/Irodori worker capabilities")

    # 3. list-characters
    p_chars = sub.add_parser("list-characters", help="List characters and their presets")
    p_chars.add_argument("--include-archived", action="store_true")
    p_chars.add_argument("--include-system", action="store_true")

    # 4. quick-synthesize
    p_quick = sub.add_parser("quick-synthesize", help="Synchronously synthesize a standalone WAV")
    p_quick.add_argument("--text", required=True, help="Dialogue text to synthesize")
    p_quick.add_argument("--caption", default=None, help="Voice style / acting caption")
    p_quick.add_argument("--character-slug", default=None, help="Character slug (resolves default preset)")
    p_quick.add_argument("--preset-id", default=None, help="Explicit preset UUID")
    p_quick.add_argument("--base-model", default=None)
    p_quick.add_argument("--model-precision", default=None)
    p_quick.add_argument("--duration-mode", choices=["auto", "speed", "seconds"], default=None)
    p_quick.add_argument("--speed", type=float, default=1.0)
    p_quick.add_argument("--target-seconds", type=float, default=None)
    p_quick.add_argument("--no-dictionary", action="store_true", help="Disable reading dictionary")
    p_quick.add_argument("--seed", type=int, default=None)

    # 5. list-projects
    p_lp = sub.add_parser("list-projects", help="List projects")
    p_lp.add_argument("--include-archived", action="store_true")

    # 6. create-project
    p_cp = sub.add_parser("create-project", help="Create a new project")
    p_cp.add_argument("--name", required=True)
    p_cp.add_argument("--project-type", choices=["video_script", "voice_library"], default="video_script")
    p_cp.add_argument("--description", default="")
    p_cp.add_argument("--notes", default="")

    # 7. add-dialogues
    p_ad = sub.add_parser("add-dialogues", help="Bulk-add dialogue lines to a project")
    p_ad.add_argument("--project-id", required=True)
    p_ad.add_argument("--items-json", default=None, help="JSON array of dialogue objects")
    p_ad.add_argument("--items-file", default=None, help="Path to JSON file (or '-' for stdin)")

    # 8. generate-and-wait
    p_gw = sub.add_parser("generate-and-wait", help="Validate, enqueue jobs, wait for completion, and return Takes")
    p_gw.add_argument(
        "--dialogue-character-id",
        action="append",
        required=True,
        help="Target dialogue_character_id (repeatable or comma-separated)",
    )
    p_gw.add_argument("--num-candidates", type=int, default=1)
    p_gw.add_argument(
        "--order-strategy",
        choices=["script_order", "optimize_model_lora", "by_character"],
        default="optimize_model_lora",
    )
    lora_grp = p_gw.add_mutually_exclusive_group()
    lora_grp.add_argument("--use-lora", dest="use_lora", action="store_true", default=None)
    lora_grp.add_argument("--no-lora", dest="use_lora", action="store_false")
    p_gw.add_argument("--skip-invalid", action="store_true")
    p_gw.add_argument("--timeout-sec", type=float, default=600.0)
    p_gw.add_argument("--poll-interval-sec", type=float, default=0.5)

    # 9. list-takes
    p_lt = sub.add_parser("list-takes", help="List Takes for a dialogue-character assignment")
    p_lt.add_argument("--dialogue-character-id", required=True)

    # 10. adopt-take
    p_at = sub.add_parser("adopt-take", help="Adopt a Take for a dialogue-character assignment")
    p_at.add_argument("--dialogue-character-id", required=True)
    p_at.add_argument("--take-id", required=True)

    # 11. export-audio
    p_ex = sub.add_parser("export-audio", help="Batch-export adopted audio with manifests")
    p_ex.add_argument("--project-id", required=True)
    p_ex.add_argument(
        "--selection-mode",
        choices=["adopted_only", "adopted_or_latest"],
        default="adopted_only",
    )
    p_ex.add_argument("--character-slug", action="append", default=None)
    p_ex.add_argument("--character-id", action="append", default=None)
    p_ex.add_argument("--category", action="append", default=None)
    p_ex.add_argument("--dialogue-character-id", action="append", default=None)
    p_ex.add_argument("--filename-template", default=None)
    p_ex.add_argument("--output-dir", default=None)
    p_ex.add_argument("--no-json-manifest", action="store_true")
    p_ex.add_argument("--no-csv-manifest", action="store_true")
    p_ex.add_argument("--escape-csv-formulas", action="store_true")

    # 12. preview-dictionary
    p_dp = sub.add_parser("preview-dictionary", help="Preview dictionary and inline ruby conversion")
    p_dp.add_argument("--text", required=True)
    p_dp.add_argument("--project-id", default=None)
    p_dp.add_argument("--character-slug", default=None)
    p_dp.add_argument("--preset-id", default=None)
    p_dp.add_argument("--disabled", action="store_true")

    # 13. add-dictionary-entry
    p_de = sub.add_parser("add-dictionary-entry", help="Add a reading entry to a dictionary")
    p_de.add_argument("--surface", required=True)
    p_de.add_argument("--reading", required=True)
    p_de.add_argument("--dictionary-id", default=None)
    p_de.add_argument("--category", default="")
    p_de.add_argument(
        "--match-type",
        choices=["exact", "word_boundary", "case_insensitive"],
        default="exact",
    )
    p_de.add_argument("--priority", type=int, default=100)
    p_de.add_argument("--notes", default="")

    return parser


def _dispatch(args: argparse.Namespace, client: GochamazeVoxClient) -> Any:
    cmd = args.command
    if cmd == "health":
        return client.health()
    if cmd == "diagnostics":
        return client.diagnostics(probe_worker=args.probe_worker)
    if cmd == "list-characters":
        return client.list_characters(
            include_archived=args.include_archived,
            include_system=args.include_system,
        )
    if cmd == "quick-synthesize":
        return client.quick_synthesize(
            text=args.text,
            caption=args.caption,
            character_slug=args.character_slug,
            preset_id=args.preset_id,
            base_model=args.base_model,
            model_precision=args.model_precision,
            duration_mode=args.duration_mode,
            speed=args.speed,
            target_seconds=args.target_seconds,
            apply_dictionary=not args.no_dictionary,
            seed=args.seed,
        )
    if cmd == "list-projects":
        return client.list_projects(include_archived=args.include_archived)
    if cmd == "create-project":
        return client.create_project(
            name=args.name,
            project_type=args.project_type,
            description=args.description,
            notes=args.notes,
        )
    if cmd == "add-dialogues":
        items = _load_items_payload(args.items_json, args.items_file)
        return client.add_dialogues(project_id=args.project_id, items=items)
    if cmd == "generate-and-wait":
        return client.generate_and_wait(
            dialogue_character_ids=_split_csv_list(args.dialogue_character_id),
            num_candidates=args.num_candidates,
            order_strategy=args.order_strategy,
            use_lora=args.use_lora,
            skip_invalid=args.skip_invalid,
            timeout_sec=args.timeout_sec,
            poll_interval_sec=args.poll_interval_sec,
        )
    if cmd == "list-takes":
        return client.list_takes(dialogue_character_id=args.dialogue_character_id)
    if cmd == "adopt-take":
        return client.adopt_take(
            dialogue_character_id=args.dialogue_character_id,
            take_id=args.take_id,
        )
    if cmd == "export-audio":
        return client.export_audio(
            project_id=args.project_id,
            selection_mode=args.selection_mode,
            character_ids=_split_csv_list(args.character_id) or None,
            character_slugs=_split_csv_list(args.character_slug) or None,
            categories=_split_csv_list(args.category) or None,
            dialogue_character_ids=_split_csv_list(args.dialogue_character_id) or None,
            filename_template=args.filename_template,
            output_dir=args.output_dir,
            include_json_manifest=not args.no_json_manifest,
            include_csv_manifest=not args.no_csv_manifest,
            escape_csv_formulas=args.escape_csv_formulas,
        )
    if cmd == "preview-dictionary":
        return client.preview_dictionary(
            text=args.text,
            project_id=args.project_id,
            character_slug=args.character_slug,
            preset_id=args.preset_id,
            enabled=not args.disabled,
        )
    if cmd == "add-dictionary-entry":
        return client.add_dictionary_entry(
            surface=args.surface,
            reading=args.reading,
            dictionary_id=args.dictionary_id,
            category=args.category,
            match_type=args.match_type,
            priority=args.priority,
            notes=args.notes,
        )
    raise AgentApiError(f"Unsupported command: {cmd}", code="UNKNOWN_COMMAND")


def run_cli(
    argv: list[str] | None = None,
    *,
    client: GochamazeVoxClient | None = None,
) -> tuple[int, dict[str, Any]]:
    """Execute CLI arguments and return (exit_code, response_dict)."""
    parser = build_parser()
    args = parser.parse_args(argv)
    owned = client is None
    active_client = client or GochamazeVoxClient(base_url=args.base_url, timeout=args.timeout)
    try:
        data = _dispatch(args, active_client)
        return 0, {"ok": True, "data": data}
    except ServerNotRunningError as exc:
        return 2, {"ok": False, "error": exc.to_dict()}
    except GochamazeVoxError as exc:
        return 1, {"ok": False, "error": exc.to_dict()}
    finally:
        if owned:
            active_client.close()


def main(argv: list[str] | None = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    code, payload = run_cli(argv)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    raise SystemExit(code)


if __name__ == "__main__":
    main()
