"""Command-line adapter for an already running local GochamazeVox."""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
import uuid

from app import __version__
from app.local_client import DEFAULT_URL, URL_ENV, AppUnavailable, Client, ToolError
from app.operations import Tools

FILTERS = ("ungenerated", "unadopted", "stale", "all")


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)

    def error(self, message):
        raise ValueError(message)


def parse(argv):
    common = Parser(add_help=False)
    common.add_argument("--expect-data-dir", help="verify an absolute DB 9 data directory before each operation")
    common.add_argument("--url", help="http://127.0.0.1:<port>")
    common.add_argument("--json", action="store_true", help="one UTF-8 JSON value on stdout")
    common.add_argument("--quiet", action="store_true", help="suppress progress on stderr")
    flags, rest = common.parse_known_args(argv)
    parser = Parser(prog="gochamazevox", parents=[common], description=__doc__)
    parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("health", help="check application identity, version and capabilities")
    for name, summary in (("project", "list projects"), ("line", "list lines in a project")):
        sub = commands.add_parser(name, help=summary).add_subparsers(dest="action", required=True)
        listing = sub.add_parser("list")
        if name == "line":
            listing.add_argument("--project-id", required=True)
            listing.add_argument("--filter", choices=FILTERS, default="all")
            listing.add_argument("--offset", type=int, default=0)
            listing.add_argument("--limit", type=int)
    generate = commands.add_parser("generate", help="preview or queue local generation")
    selection = generate.add_mutually_exclusive_group(required=True)
    selection.add_argument("--filter", choices=FILTERS)
    selection.add_argument("--line-id", action="append", help="repeat to select multiple lines")
    generate.add_argument("--takes", type=int, required=True)
    generate.add_argument("--mode", choices=("add", "total"), default="add")
    generate.add_argument("--base-seed", type=int)
    generate.add_argument("--request-id", help="reuse only to reconnect to this exact request")
    generate.add_argument("--preview-token", help="require a match with a previous dry run")
    jobs = commands.add_parser("job", help="inspect or retry local jobs").add_subparsers(dest="action", required=True)
    status = jobs.add_parser("status", help="check status of a request or job")
    target = status.add_mutually_exclusive_group(required=True)
    target.add_argument("--request-id")
    target.add_argument("--job-id")
    retry = jobs.add_parser("retry", help="retry the remaining takes of one failed local job")
    retry.add_argument("--job-id", required=True)
    for sub in (generate, status, retry):
        sub.add_argument("--wait", action="store_true", help="watch only the selected jobs")
        sub.add_argument("--timeout", type=float, default=3600, help="seconds to watch, default 3600")
    export = commands.add_parser("export", help="export adopted takes to a new directory")
    export.add_argument("--line-id", action="append")
    for flag in ("combined-srt", "combined-wav", "per-line-srt", "speaker-names"):
        export.add_argument("--" + flag, action=argparse.BooleanOptionalAction)
    export.add_argument("--gap-sec", type=float)
    for sub in (generate, export):
        sub.add_argument("--project-id", required=True)
        sub.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(rest, namespace=flags)
    if args.url is None:
        if args.expect_data_dir is not None:
            parser.error("--expect-data-dir requires --url")
        args.url = os.environ.get(URL_ENV) or DEFAULT_URL
    if hasattr(args, "timeout") and (not math.isfinite(args.timeout) or args.timeout <= 0):
        parser.error("--timeout must be positive")
    if getattr(args, "dry_run", False) and getattr(args, "wait", False):
        parser.error("--dry-run cannot wait")
    for flag, attr in (("--url", "url"), ("--project-id", "project_id"), ("--request-id", "request_id"),
                       ("--preview-token", "preview_token"), ("--job-id", "job_id")):
        val = getattr(args, attr, None)
        if val is not None and not val.strip():
            parser.error(f"{flag} cannot be empty")
    if any(not item.strip() for item in (getattr(args, "line_id", None) or ())):
        parser.error("--line-id cannot be empty")
    return args


def report(args, message):
    if not args.quiet:
        print(message, file=sys.stderr, flush=True)


def monitor(tools, args, receipt):
    ids = receipt["job_ids"]
    if not ids:
        return 0, {**receipt, "status": "skipped", "jobs": []}
    if not args.wait and getattr(args, "action", None) != "status":
        return 0, {**receipt, "status": "accepted"}
    # Python 3.12 on Windows uses a coarser clock for monotonic than for socket timeouts.
    deadline = time.perf_counter() + args.timeout
    if args.wait:
        tools.client.deadline = deadline
    output = dict(receipt)
    last = None
    while True:
        try:
            jobs = tools.handlers["list_jobs"]({"project_id": receipt["project_id"], "job_ids": ids})
            paused = (any(job["status"] == "queued" for job in jobs)
                      and not any(job["status"] == "running" for job in jobs)
                      and tools.generation_status({})["paused"])
        except AppUnavailable:
            if args.wait and time.perf_counter() >= deadline:
                return 5, {**output, "status": "timeout"}
            raise
        if {job["id"] for job in jobs} != set(ids):
            raise ToolError({"status": 409, "error": "jobs_missing"})
        done = sum(j["done_count"] for j in jobs)
        total = sum(j["requested_count"] for j in jobs)
        output.update(jobs=jobs, done=done, total=total)
        states = {j["status"] for j in jobs}
        if not states.intersection({"queued", "running", "paused"}):
            if states == {"done"}:
                return 0, {**output, "status": "done"}
            result = "canceled" if "failed" not in states else "partial" if done else "failed"
            return 4, {**output, "status": result}
        if "paused" in states or paused:
            return 3, {**output, "status": "paused"}
        if not args.wait:
            return 0, {**output, "status": "running" if "running" in states else "queued"}
        remaining = deadline - time.perf_counter()
        if remaining <= 0:
            return 5, {**output, "status": "timeout"}
        if last != done:
            report(args, f"{done}/{total}")
            last = done
        time.sleep(min(.5, remaining))


def generate(tools, args):
    call = tools.handlers
    if not args.dry_run:
        args.request_id = args.request_id or str(uuid.uuid4())
        report(args, f"request_id={args.request_id}")
        try:
            previous = call["get_request"]({"request_id": args.request_id})
        except ToolError as exc:
            if exc.payload.get("status") != 404 or exc.payload.get("error") != "not_found":
                raise
        else:
            # A dynamic selection may be empty now. Recover without evaluating it again.
            expected = dict(project_id=args.project_id, count=args.takes, mode=args.mode,
                            base_seed=args.base_seed, selector=args.filter)
            if (any(previous.get(k) != v for k, v in expected.items())
                    or args.preview_token and previous.get("preview_token") != args.preview_token
                    or args.line_id and sorted(previous["line_ids"]) != sorted(args.line_id)):
                raise ToolError({"status": 409, "error": "request_conflict"})
            return monitor(tools, args, {**previous, "reconnected": True})
    ids = args.line_id
    if not ids:
        ids = [row["id"] for row in call["list_lines"]({"project_id": args.project_id, "filter": args.filter})]
        if not ids:
            if not 1 <= args.takes <= 20 or (args.base_seed is not None and not 0 <= args.base_seed <= 2**62):
                raise ToolError({"status": 422, "error": "invalid_arguments"})
            if args.preview_token is not None:
                raise ToolError({"status": 409, "error": "preview_changed"})
            if args.dry_run:
                return 0, {"project_id": args.project_id, "location": "local", "mode": args.mode,
                           "lines": [], "total": 0, "status": "preview"}
            return 0, {"project_id": args.project_id, "job_ids": [], "skipped_line_ids": [],
                       "request_id": args.request_id, "status": "skipped", "jobs": []}
    if len(ids) != len(set(ids)):
        raise ValueError("empty or duplicate line selection")
    body = dict(project_id=args.project_id, line_ids=ids, count=args.takes, mode=args.mode)
    if args.base_seed is not None:
        body["base_seed"] = args.base_seed
    preview = call["preview_generation"](body)
    if args.preview_token is not None and args.preview_token != preview["preview_token"]:
        raise ToolError({"status": 409, "error": "preview_changed"})
    if any(item["error"] and item["add"] for item in preview["lines"]):
        return 3, {**preview, "status": "blocked"}
    if args.dry_run:
        return 0, {**preview, "status": "preview"}
    result = tools.generate({**body, "request_id": args.request_id, "preview_token": preview["preview_token"]},
                            selector=args.filter)
    return monitor(tools, args, {**result, "project_id": args.project_id})


def execute(tools, args):
    call = tools.handlers
    info = call["get_app_info"]({})
    if args.command == "health":
        return 0, info
    if args.command == "project":
        return 0, call["list_projects"]({})
    if args.command == "line":
        return 0, call["list_lines"]({k: getattr(args, k) for k in ("project_id", "filter", "offset", "limit")
                                      if getattr(args, k) is not None})
    if args.command == "export":
        options = ("project_id", "combined_srt", "combined_wav", "per_line_srt", "speaker_names", "gap_sec")
        body = {k: getattr(args, k) for k in options if getattr(args, k) is not None}
        body["scope"] = "selected" if args.line_id else "all"
        if args.line_id:
            body["line_ids"] = args.line_id
        return 0, call["preview_export_audio" if args.dry_run else "export_audio"](body)
    if "request_id" not in info.get("automation", []):
        raise ToolError({"status": 409, "error": "unsupported_automation"})
    if args.command == "generate":
        return generate(tools, args)
    if args.job_id:
        job = call["get_job"]({"job_id": args.job_id})
        receipt = {"project_id": job["project_id"], "job_ids": [job["id"]]}
        if args.action == "retry":
            call["retry_job"]({"project_id": job["project_id"], "job_id": args.job_id})
    else:
        receipt = call["get_request"]({"request_id": args.request_id})
    return monitor(tools, args, receipt)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    args = None
    try:
        args = parse(argv)
        code, result = execute(Tools(Client(args.url, origin="CLI", expect_data_dir=args.expect_data_dir)), args)
    except ValueError as exc:
        code, result = 1, {"error": "invalid_arguments", "message": str(exc)}
    except ToolError as exc:
        result = dict(exc.payload)
        if result.get("error") == "preview_changed":
            result.setdefault(
                "hint",
                "Generation inputs or settings changed. Run generate --dry-run again to get a new preview_token.",
            )
        status = result.get("status", 400)
        code = 3 if status in (409, 412) else 4 if status >= 500 else 1
    except (AppUnavailable, KeyError, TypeError):
        code, result = 2, {"error": "unavailable", "hint": "Check --url and the separate startup instructions in docs/CLI.md."}
    except KeyboardInterrupt:
        code, result = 130, {"status": "interrupted"}
    if code:
        if getattr(args, "request_id", None):
            result["request_id"] = args.request_id
        print(result.get("error") or result.get("status"), file=sys.stderr)
    compact = "--json" in argv
    print(json.dumps(result, ensure_ascii=False, indent=None if compact else 2))
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
