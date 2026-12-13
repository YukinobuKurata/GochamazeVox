"""Start the GochamazeVox MCP server (stdio). See docs/MCP.md.

    <repo>\\backend\\.venv\\Scripts\\python.exe <repo>\\backend\\mcp_server.py [--url http://127.0.0.1:8766]

The app itself must be running; this program only forwards the AI's requests to its local HTTP API.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.mcp.server import serve  # noqa: E402 - after the path is set


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="mcp_server.py", allow_abbrev=False)
    parser.add_argument("--url", default=None, help="http://127.0.0.1:<port>")
    parser.add_argument("--expect-data-dir", help="require this absolute DB 9 data directory")
    parser.add_argument("--read-only", action="store_true", help="only allow queries and local previews")
    parser.add_argument("--production", action="store_true", help="reviewed local production with client confirmation")
    args = parser.parse_args(argv)
    if args.url == "":
        parser.error("--url cannot be empty")
    if args.read_only and args.production:
        parser.error("choose one mode")
    if (args.production or args.read_only or args.expect_data_dir is not None) and not (args.url and args.expect_data_dir):
        parser.error("guarded mode requires --url and --expect-data-dir")
    try:
        serve(base_url=args.url, expect_data_dir=args.expect_data_dir, read_only=args.read_only,
              production_mode=args.production)
    except (ValueError, OSError, RuntimeError):
        parser.error("invalid local URL or expected data directory")


if __name__ == "__main__":
    main()
