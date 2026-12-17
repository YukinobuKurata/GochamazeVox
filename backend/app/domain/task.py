"""A generation task: what to generate for one line, independent of where it runs (D-41).

The worker request used to carry absolute paths of this PC. A task names its input files by
SHA-256 instead, so the same task can run on this PC, on Google Colab, or anywhere else, and the
results can be matched back to the line. ``worker_request`` turns a task into the worker's
``generate`` request for one place, given a function that finds each file there.
"""
from __future__ import annotations

import re
import secrets
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.domain.seeds import candidate_seed

TASK_SCHEMA = "gochamazevox-generation-task"
TASK_VERSION = 1
PACKAGE_SCHEMA = "gochamazevox-task-package"
RESULTS_SCHEMA = "gochamazevox-task-results"
EXCHANGE_VERSION = 1

# SamplingRequest fields that name files. Everything else in the request is a plain value.
FILE_FIELDS = ("ref_wav", "ref_wavs", "ref_embed", "lora_adapter")
MAX_TASK_TAKES = 200
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class TaskError(ValueError):
    """A task or a package that this app does not accept. ``code`` is shown to the user."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


def new_task_id() -> str:
    return "t" + secrets.token_hex(12)


def file_entries(plan: Any, data_dir: Path) -> list[dict[str, Any]]:
    """The input files of a voice plan, in the order v5 gets them."""
    entries: list[dict[str, Any]] = []
    field = "ref_wav" if len(plan.ref_paths) == 1 else "ref_wavs"
    for path, sha in zip(plan.ref_paths, plan.ref_sha256, strict=True):
        entries.append(_entry(field, Path(path), sha, data_dir))
    if plan.si_path is not None:
        entries.append(_entry("ref_embed", Path(plan.si_path), plan.si_sha256 or "", data_dir))
    if plan.lora_path is not None:
        entries.append(_entry("lora_adapter", Path(plan.lora_path), plan.lora_sha256 or "", data_dir))
    return entries


def _entry(field: str, path: Path, sha256: str, data_dir: Path) -> dict[str, Any]:
    try:
        rel = path.resolve().relative_to(data_dir.resolve()).as_posix()
    except ValueError:
        rel = ""
    return {"field": field, "sha256": str(sha256).lower(), "name": path.name, "rel_path": rel}


def build_task(
    *,
    line_id: str,
    project_id: str,
    fields: dict[str, Any],
    plan: Any,
    data_dir: Path,
    fingerprint: str,
    fingerprint_parts: dict[str, str],
    model_kind: str,
    base_seed: int,
    first_index: int,
    count: int,
    out_names: list[str] | None = None,
    job_id: str | None = None,
    task_id: str | None = None,
) -> dict[str, Any]:
    request = {k: v for k, v in fields.items() if k not in FILE_FIELDS}
    task = {
        "schema": TASK_SCHEMA,
        "version": TASK_VERSION,
        "task_id": task_id or new_task_id(),
        "job_id": job_id,
        "line_id": line_id,
        "project_id": project_id,
        "fingerprint": fingerprint,
        "fingerprint_parts": dict(fingerprint_parts),
        "model_kind": model_kind,
        "request": request,
        "files": file_entries(plan, data_dir),
        "voice": {
            "mode": plan.mode, "character": plan.character_slug, "ref_set": plan.ref_set_name,
            "speed": plan.speed, "warnings": list(plan.warnings),
        },
        "base_seed": int(base_seed),
        "first_index": int(first_index),
        "count": int(count),
        "out_names": list(out_names) if out_names is not None else None,
    }
    validate_task(task, strict=False, local=True)
    return task


def take_seed(task: dict[str, Any], index: int) -> int:
    """Seed of the task's take ``index`` (0-based within the task)."""
    return candidate_seed(task["base_seed"], task["first_index"] + index)


def worker_request(
    task: dict[str, Any], locate: Callable[[dict[str, Any]], Path], *, first: int = 0, count: int | None = None
) -> dict[str, Any]:
    """The worker's ``generate`` request for takes ``first`` .. ``first + count - 1`` of the task."""
    count = task["count"] - first if count is None else count
    if first < 0 or count < 1 or first + count > task["count"]:
        raise TaskError("bad_range", f"{first}+{count} of {task['count']}")
    request = dict(task["request"])
    refs = [str(locate(f)) for f in task["files"] if f["field"] in ("ref_wav", "ref_wavs")]
    if len(refs) == 1:
        request["ref_wav"] = refs[0]
    elif refs:
        request["ref_wavs"] = refs
    for f in task["files"]:
        if f["field"] in ("ref_embed", "lora_adapter"):
            request[f["field"]] = str(locate(f))
    request["num_candidates"] = count
    request["seed"] = take_seed(task, first)
    return request


def validate_task(task: Any, *, strict: bool = True, local: bool = False) -> dict[str, Any]:
    """Check the shape of a task. ``strict`` (tasks read back from a package) also requires real
    SHA-256 values, because files are matched by them."""
    if not isinstance(task, dict):
        raise TaskError("bad_task", "not an object")
    if task.get("schema") != TASK_SCHEMA or task.get("version") != TASK_VERSION:
        raise TaskError("unsupported_task", f"{task.get('schema')} {task.get('version')}")
    for key in ("task_id", "line_id"):
        if not isinstance(task.get(key), str) or not _ID.match(task[key]):
            raise TaskError("bad_task", key)
    if not isinstance(task.get("fingerprint"), str) or not task["fingerprint"]:
        raise TaskError("bad_task", "fingerprint")
    if task.get("model_kind") not in ("normal", "int8") and not (local and task.get("model_kind") == "pdd4"):
        raise TaskError("bad_task", "model_kind")
    request = task.get("request")
    if not isinstance(request, dict) or any(k in request for k in (*FILE_FIELDS, "seed", "num_candidates")):
        raise TaskError("bad_task", "request")
    files = task.get("files")
    if not isinstance(files, list):
        raise TaskError("bad_task", "files")
    for f in files:
        if not isinstance(f, dict) or f.get("field") not in FILE_FIELDS:
            raise TaskError("bad_task", "file entry")
        if strict and not _SHA256.match(str(f.get("sha256", ""))):
            raise TaskError("bad_task", "file sha256")
        if not isinstance(f.get("name"), str) or "/" in f["name"] or "\\" in f["name"]:
            raise TaskError("bad_task", "file name")
    for key in ("base_seed", "first_index", "count"):
        if not isinstance(task.get(key), int) or isinstance(task.get(key), bool) or task[key] < 0:
            raise TaskError("bad_task", key)
    if not 1 <= task["count"] <= MAX_TASK_TAKES:
        raise TaskError("bad_task", "count")
    names = task.get("out_names")
    if names is not None and (not isinstance(names, list) or len(names) != task["count"]):
        raise TaskError("bad_task", "out_names")
    return task


def public_task(task: dict[str, Any]) -> dict[str, Any]:
    """The task as written into a package: no paths of this PC."""
    out = {k: v for k, v in task.items() if k not in ("out_names", "job_id")}
    out["files"] = [{k: v for k, v in f.items() if k != "rel_path"} for f in task["files"]]
    return out
