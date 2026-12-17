"""Runners: where a generation task runs (D-42, docs/ARCHITECTURE.md chapter 3).

The generation queue hands a task (``app.domain.task``) to a runner and gets back the takes,
already placed in the app's take folder. The queue does not know where the work ran.

- ``LocalRunner``: this PC, through the engine and the v5 worker (the stage-2 code, unchanged).
- The Colab runner (stage C2) implements the same methods.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from app.core.security import is_within
from app.domain.task import TaskError, worker_request
from app.engine.engine import Engine

LOCATIONS = ("local", "colab", "external")


class Runner(Protocol):
    location: str
    chunk_size: int

    def run(
        self, task: dict[str, Any], settings: dict[str, Any], dest_dir: Path, canceled: Callable[[], bool]
    ) -> dict[str, Any]:
        """Generate all takes of ``task`` into ``dest_dir`` under ``task["out_names"]``.

        Returns ``{"takes": [{"path", "duration_sec", "sample_rate", "seed", "head_trim_sec"}],
        "messages": [...], "runtime": {"location", "gpu_name", "model", "versions"}}``.
        Raises the engine's errors (``WorkerReplyError`` with ``OOM``/``CANCELED``, ...).
        """
        ...

    def cancel(self, job_id: str) -> None: ...
    def release(self) -> dict[str, Any]: ...
    def stop(self) -> None: ...
    def snapshot(self) -> dict[str, Any]: ...


class LocalRunner:
    location = "local"

    def __init__(self, engine: Engine, data_dir: Path) -> None:
        self.engine = engine
        self.data_dir = data_dir

    @property
    def chunk_size(self) -> int:
        return self.engine.chunk_size

    @chunk_size.setter
    def chunk_size(self, value: int) -> None:
        self.engine.chunk_size = value

    def _locate(self, entry: dict[str, Any]) -> Path:
        rel = entry.get("rel_path") or ""
        path = (self.data_dir / rel).resolve()
        if not rel or not is_within(path, self.data_dir):
            raise TaskError("file_outside_data", entry.get("name", ""))
        return path

    def run(
        self, task: dict[str, Any], settings: dict[str, Any], dest_dir: Path, canceled: Callable[[], bool]
    ) -> dict[str, Any]:
        names = task.get("out_names") or []
        if len(names) != task["count"]:
            raise TaskError("bad_task", "out_names")
        request = worker_request(task, self._locate)
        out_paths = [str(dest_dir / name) for name in names]
        reply = self.engine.generate(settings, task.get("job_id") or task["task_id"], request, out_paths, canceled=canceled)
        hello = self.engine.hello or {}
        return {
            "takes": reply.get("takes", []),
            "messages": reply.get("messages", []),
            "runtime": {
                "location": self.location,
                "gpu_name": (hello.get("gpu") or {}).get("name"),
                "model": {**(self.engine.loaded_key or {}), "num_steps": request.get("num_steps", 40)},
                "versions": hello.get("versions") or {},
            },
        }

    def cancel(self, job_id: str) -> None:
        self.engine.cancel(job_id)

    def release(self) -> dict[str, Any]:
        return self.engine.release_vram()

    def stop(self) -> None:
        self.engine.stop()

    def snapshot(self) -> dict[str, Any]:
        return {"location": self.location, **self.engine.snapshot()}
