"""The engine: starts the worker when needed, loads the model, and restarts after a crash.

Decisions 7-11 (load on first generation), 26-5 (restart without user action), 7-4 (split and
halve the chunk size after running out of GPU memory, remembered until the model is reloaded).
"""
from __future__ import annotations

import logging
import os
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.core.config import repo_root
from app.domain.batching import INITIAL_CHUNK
from app.engine.client import WorkerClient, WorkerCommand, WorkerCrashed, WorkerReplyError

log = logging.getLogger(__name__)

VERIFIED_V5_COMMIT = "8761685dfca6fa5fd56a4f1db0316f8254a4ee6a"
PDD4_COMMIT = "671c62b078acc6477662488d12da8e5814029e45"
WORKER_SCRIPT = "backend/worker/itts_v5_worker.py"


class EngineNotConfigured(Exception):
    def __init__(self, what: str) -> None:
        super().__init__(what)
        self.what = what


def default_python(itts_dir: Path) -> Path:
    return itts_dir / ".venv" / "Scripts" / "python.exe"


def runtime_paths(settings: dict[str, Any]) -> tuple[str, str]:
    prefix = "pdd4" if settings.get("model_kind") == "pdd4" else "itts_v5"
    return tuple((settings.get(f"{prefix}_{key}") or "").strip() for key in ("dir", "python"))


def model_runtime_key(settings: dict[str, Any]) -> dict[str, Any]:
    """RuntimeKey fields for the chosen model (same as the stage-1 trials: model and codec on CUDA,
    codec FP32; INT8 weight-only runs in BF16)."""
    kind = settings.get("model_kind", "normal")
    path = settings.get(f"model_{kind}_path") or ""
    if not path:
        raise EngineNotConfigured("model_path")
    return {
        "checkpoint": str(Path(path)),
        "model_device": "cuda",
        "model_precision": "bf16" if kind == "int8" else "fp32",
        "codec_device": "cuda",
        "codec_precision": "fp32",
    }


def v5_worker_command(settings: dict[str, Any]) -> WorkerCommand:
    folder, executable = runtime_paths(settings)
    if not folder:
        raise EngineNotConfigured("itts_v5_dir")
    itts_dir = Path(folder)
    python = Path(executable or default_python(itts_dir))
    if not itts_dir.is_dir():
        raise EngineNotConfigured("itts_v5_dir")
    if not python.is_file():
        raise EngineNotConfigured("itts_v5_python")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("VIRTUAL_ENV", "PYTHONPATH", "UV_"))}
    env.update({"HF_HUB_OFFLINE": "1", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"})
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    args = [str(python), str(repo_root() / WORKER_SCRIPT)]
    if settings.get("model_kind") == "pdd4":
        args.append("--pdd4")
    return WorkerCommand(args, itts_dir, env)


def fake_worker_command(extra_env: dict[str, str] | None = None) -> WorkerCommand:
    """For automated tests only (AGENTS.md rule 3)."""
    env = dict(os.environ)
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", **(extra_env or {})})
    script = Path(__file__).with_name("fake_worker.py")
    return WorkerCommand([sys.executable, str(script)], script.parent, env)


class Engine:
    def __init__(
        self,
        command_factory: Callable[[dict[str, Any]], WorkerCommand],
        on_event: Callable[[dict[str, Any]], None],
    ) -> None:
        self.command_factory = command_factory
        self.on_event = on_event
        self._client: WorkerClient | None = None
        self._worker_identity = None
        self._lock = threading.RLock()
        self.state = "stopped"  # stopped / starting / idle / loading / generating
        self.hello: dict[str, Any] | None = None
        self.loaded_key: dict[str, Any] | None = None
        self.chunk_size = INITIAL_CHUNK
        self.last_error: str | None = None

    # ---------------------------------------------------------------------------- state
    def snapshot(self) -> dict[str, Any]:
        loaded = self.loaded_key or {}
        return {
            "state": self.state,
            "model_loaded": bool(self.loaded_key),
            "model_precision": loaded.get("model_precision"),
            "chunk_size": self.chunk_size,
            "gpu": (self.hello or {}).get("gpu"),
            "versions": (self.hello or {}).get("versions"),
            "last_error": self.last_error,
        }

    @staticmethod
    def _identity(settings: dict[str, Any]) -> tuple[bool, str, str]:
        return (settings.get("model_kind") == "pdd4", *runtime_paths(settings))

    def stop_if_changed(self, settings: dict[str, Any]) -> None:
        """Release the old runtime immediately, including when the new paths are incomplete."""
        with self._lock:
            if self._client and self.state == "idle" and self._worker_identity != self._identity(settings):
                self.stop()

    def _ensure_started(self, settings: dict[str, Any]) -> WorkerClient:
        with self._lock:
            identity = self._identity(settings)
            if self._client is not None and self._client.alive:
                if self._worker_identity == identity:
                    return self._client
                if self.state == "generating":
                    raise WorkerReplyError("GENERATION_RUNNING")
                self.stop()
            if self._client is not None:
                log.warning("The worker stopped; starting it again")
            self._forget()
            self.state = "starting"
            client = WorkerClient(self.command_factory(settings), self.on_event)
            try:
                client.start()
                self.hello = client.request("hello", timeout=180)
            except Exception:
                self.state = "stopped"
                client.stop(timeout=2)
                raise
            self._worker_identity = identity
            self._client = client
            self.state = "idle"
            return client

    def _forget(self) -> None:
        self._client = None
        self._worker_identity = None
        self.hello = None
        self.loaded_key = None
        self.chunk_size = INITIAL_CHUNK

    def ensure_loaded(self, settings: dict[str, Any]) -> WorkerClient:
        key = model_runtime_key(settings)
        client = self._ensure_started(settings)
        with self._lock:
            if self.loaded_key == key:
                return client
            self.loaded_key = None
            self.state = "loading"
            try:
                client.request("load", runtime_key=key)
            finally:
                self.state = "idle"
            self.loaded_key = key
            self.chunk_size = INITIAL_CHUNK
            return client

    # -------------------------------------------------------------------------- actions
    def generate(
        self,
        settings: dict[str, Any],
        job_id: str,
        request: dict[str, Any],
        out_paths: list[str],
        canceled: Callable[[], bool] = lambda: False,
    ) -> dict[str, Any]:
        if canceled():
            raise WorkerReplyError("CANCELED")
        with self._lock:
            client = self.ensure_loaded(settings)
            self.state = "generating"
        try:
            return client.request("generate", job_id=job_id, request=request, out_paths=out_paths, canceled=canceled)
        except WorkerCrashed:
            self._forget()
            raise
        finally:
            if self.state == "generating":
                self.state = "idle" if self._client else "stopped"

    def cancel(self, job_id: str) -> None:
        client = self._client
        if client is not None:
            client.cancel(job_id)

    def release_vram(self) -> dict[str, Any]:
        """Unload the model (decision 26-5, I02). The next generation loads it again."""
        with self._lock:
            client = self._client
            if client is None or not client.alive:
                self._forget()
                self.state = "stopped"
                return {"released": False}
            reply = client.request("unload", timeout=120)
            self.loaded_key = None
            self.chunk_size = INITIAL_CHUNK
            return {"released": True, "vram": reply.get("vram", {})}

    def probe(self, settings: dict[str, Any]) -> dict[str, Any]:
        client = self._ensure_started(settings)
        kinds = ("pdd4",) if settings.get("model_kind") == "pdd4" else ("normal", "int8")
        checkpoints = {kind: settings.get(f"model_{kind}_path") for kind in kinds}
        return {"hello": self.hello, "probe": client.request("probe_env", timeout=120, checkpoints=checkpoints)}

    def stop(self) -> None:
        with self._lock:
            if self._client is not None:
                self._client.stop()
            self._forget()
            self.state = "stopped"


__all__ = [
    "Engine",
    "EngineNotConfigured",
    "VERIFIED_V5_COMMIT",
    "WorkerCrashed",
    "WorkerReplyError",
    "default_python",
    "fake_worker_command",
    "model_runtime_key",
    "v5_worker_command",
]
