"""Start the GochamazeVox MCP server (stdio). See docs/MCP.md.

    <repo>\\backend\\.venv\\Scripts\\python.exe <repo>\\backend\\mcp_server.py [--url http://127.0.0.1:8766]

The app itself must be running; this program only forwards the AI's requests to its local HTTP API.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.mcp.server import serve  # noqa: E402 - after the path is set


def main() -> None:
    args = sys.argv[1:]
    url = args[args.index("--url") + 1] if "--url" in args and args.index("--url") + 1 < len(args) else None
    serve(base_url=url)


if __name__ == "__main__":
    main()
