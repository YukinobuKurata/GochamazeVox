"""The v5 worker runs in another environment; here we only check that it compiles and keeps the
rules that do not need torch."""
from __future__ import annotations

import py_compile
import subprocess
import sys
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


def test_offline_worker_diagnosis(tmp_path: Path) -> None:
    # The worker redirects stdout at import. Keep that change in a subprocess.
    script = """
import runpy, sys, types
from pathlib import Path
sys.modules["torch"] = types.SimpleNamespace(cuda=types.SimpleNamespace(OutOfMemoryError=MemoryError))
sys.modules["huggingface_hub"] = types.SimpleNamespace(
    constants=types.SimpleNamespace(HF_HUB_CACHE=str(Path.cwd())),
    try_to_load_from_cache=lambda repo, name: str(Path(name)) if Path(name).is_file() else None,
)
worker = runpy.run_path(sys.argv[1])
repo = worker["CODEC_REPO"]
Path("models--" + repo.replace("/", "--")).mkdir()
assert not worker["_hf_cached"](repo)
Path("weights.pth").touch()
assert worker["_hf_cached"](repo)
classify = worker["_classify"]
assert classify(FileNotFoundError(2, "missing", repo), loading=True).code == "AUX_MODEL_NOT_FOUND"
assert classify(FileNotFoundError("tokenizer"), loading=True).code == "MODEL_NOT_FOUND"
assert classify(FileNotFoundError("reference.wav")).code == "REF_NOT_FOUND"
assert classify(FileNotFoundError("LoRA adapter")).code == "LORA_NOT_FOUND"
"""
    subprocess.run([sys.executable, "-c", script, str(WORKER)], cwd=tmp_path, check=True, timeout=15)
