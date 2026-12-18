"""Checking the Irodori-TTS v5 environment (decision 26-7). It only reads; it never installs.

Each item has a key, ok, the value found and, when something is missing, a hint key that the
screen turns into a pointer to the setup guide (written in stage 7).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from app.domain.audio_io import probe_ffmpeg
from app.engine.engine import PDD4_COMMIT, VERIFIED_V5_COMMIT, Engine, default_python, runtime_paths


def git_commit(folder: Path) -> str | None:
    git = folder / ".git"
    try:
        ref = (git / "HEAD").read_text(encoding="utf-8").strip()
        if not ref.startswith("ref: "):
            return ref
        name = ref[5:]
        if (git / name).is_file():
            return (git / name).read_text(encoding="utf-8").strip()
        for line in (git / "packed-refs").read_text(encoding="utf-8").splitlines():
            if line.endswith(" " + name):
                return line.split(" ", 1)[0]
    except OSError:
        return None
    return None


def bundled_tokenizer(checkpoint: Path) -> Path | None:
    """Same places v5 looks (checkpoint.find_bundled_tokenizer with search_parent_dir=True)."""
    for candidate in (checkpoint.parent / "tokenizer", checkpoint.parent.parent / "tokenizer"):
        if (candidate / "tokenizer_config.json").is_file():
            return candidate
    return None


def _item(key: str, ok: bool, value: Any = None, hint: str | None = None) -> dict[str, Any]:
    return {"key": key, "ok": ok, "value": value, "hint": None if ok else hint}


def runtime_items(settings: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    pdd = settings.get("model_kind") == "pdd4"
    expected_commit = PDD4_COMMIT if pdd else VERIFIED_V5_COMMIT
    folder_text, executable = runtime_paths(settings)
    folder = Path(folder_text) if folder_text else None
    folder_ok = bool(folder and folder.is_dir() and (folder / "irodori_tts").is_dir())
    items.append(_item("itts_v5_dir", folder_ok, folder_text or None, "setup_v5_folder"))
    if folder_ok and folder is not None:
        commit = git_commit(folder)
        items.append(_item("itts_v5_commit", commit == expected_commit, commit, "setup_v5_version"))
        python = Path(executable or default_python(folder))
        items.append(_item("itts_v5_python", python.is_file(), str(python), "setup_v5_python"))
    for kind in (("pdd4",) if pdd else ("normal", "int8")):
        path_text = (settings.get(f"model_{kind}_path") or "").strip()
        if not path_text:
            items.append(_item(f"model_{kind}", kind != settings.get("model_kind"), None, "setup_model"))
            continue
        path = Path(path_text)
        items.append(_item(f"model_{kind}", path.is_file(), path_text, "setup_model"))
        if path.is_file():
            tokenizer = bundled_tokenizer(path)
            if pdd and tokenizer and not (tokenizer / "tokenizer.json").is_file():
                tokenizer = None
            items.append(_item(f"tokenizer_{kind}", tokenizer is not None, str(tokenizer) if tokenizer else None, "setup_tokenizer"))
    return items


def check_environment(settings: dict[str, Any], engine: Engine | None = None) -> dict[str, Any]:
    items = runtime_items(settings)
    pdd = settings.get("model_kind") == "pdd4"
    result: dict[str, Any] = {
        "verified_commit": PDD4_COMMIT if pdd else VERIFIED_V5_COMMIT,
        "items": items,
        "worker": None,
        "ffmpeg": probe_ffmpeg(settings.get("ffmpeg_path", "")),
    }
    if engine is not None and all(i["ok"] for i in items):
        try:
            reply = engine.probe(settings)
            hello, probe = reply["hello"] or {}, reply["probe"]
            if pdd:
                items.append(_item("pdd4_weights", bool(probe.get("pdd4_weights")), None, "setup_model"))
            gpu = hello.get("gpu")
            items.append(_item("gpu", bool(gpu), gpu, "setup_gpu"))
            items.append(_item("codec_cached", bool(probe.get("codec_cached")), None, "setup_codec"))
            items.append(_item("watermark_cached", bool(probe.get("watermark_cached")), None, "setup_codec"))
            result["worker"] = {"versions": hello.get("versions")}
        except Exception as exc:  # noqa: BLE001 - reported as a failed item
            items.append(_item("worker_start", False, f"{type(exc).__name__}: {exc}", "setup_v5_python"))
    result["ok"] = all(i["ok"] for i in items)
    return result
