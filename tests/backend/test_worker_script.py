"""The v5 worker runs in another environment; here we only check that it compiles and keeps the
rules that do not need torch."""
from __future__ import annotations

import py_compile
from pathlib import Path

WORKER = Path(__file__).resolve().parents[2] / "backend" / "worker" / "itts_v5_worker.py"


def test_worker_compiles() -> None:
    py_compile.compile(str(WORKER), doraise=True)


def test_worker_imports_nothing_from_this_app() -> None:
    source = WORKER.read_text(encoding="utf-8")
    assert "from app" not in source and "import app" not in source
    # Commands are read from a private copy of stdin and libraries get an empty stdin (a library
    # touching sys.stdin while the main thread waits on it hangs on Windows). torch and v5 are
    # imported before the loop, after the v5 folder (the working directory) is put on sys.path.
    main = source[source.index("def main()"):]
    assert "sys.stdin = null_in" in main
    assert main.index("sys.path.insert(0, str(Path.cwd()))") < main.index("import torch") < main.index("for raw in commands")
